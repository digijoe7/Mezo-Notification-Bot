import logging
import json
import os
from typing import Dict, List, Set
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ConversationHandler,
    ContextTypes,
    filters
)

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Conversation states
SELECTING_GROUPS, TYPING_MESSAGE = range(2)

# File to store group information
GROUPS_FILE = 'groups_data.json'

class BroadcastBot:
    def __init__(self, token: str):
        self.token = token
        self.groups: Dict[int, dict] = self.load_groups()
        self.selected_groups: Set[int] = set()
        
    def load_groups(self) -> Dict[int, dict]:
        """Load groups data from file"""
        if os.path.exists(GROUPS_FILE):
            try:
                with open(GROUPS_FILE, 'r') as f:
                    data = json.load(f)
                    # Convert string keys back to integers
                    return {int(k): v for k, v in data.items()}
            except Exception as e:
                logger.error(f"Error loading groups: {e}")
        return {}
    
    def save_groups(self):
        """Save groups data to file"""
        try:
            with open(GROUPS_FILE, 'w') as f:
                # Convert integer keys to strings for JSON
                data = {str(k): v for k, v in self.groups.items()}
                json.dump(data, f, indent=2)
        except Exception as e:
            logger.error(f"Error saving groups: {e}")
    
    def update_group_info(self, chat_id: int, chat_title: str, chat_type: str):
        """Update or add group information"""
        self.groups[chat_id] = {
            'title': chat_title,
            'type': chat_type
        }
        self.save_groups()
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Send a message when the command /start is issued."""
        chat_type = update.effective_chat.type
        chat_id = update.effective_chat.id
        
        # Update group info if this is a group
        if chat_type in ['group', 'supergroup']:
            self.update_group_info(
                chat_id,
                update.effective_chat.title,
                chat_type
            )
            
            await update.message.reply_text(
                f"✅ Bot activated in group: {update.effective_chat.title}\n"
                f"Group ID: {chat_id}\n\n"
                "The bot can now send broadcasts to this group.\n"
                "Use /broadcast in a private chat with the bot to send messages."
            )
        else:
            # Private chat
            user = update.effective_user
            await update.message.reply_text(
                f"👋 Hello {user.first_name}!\n\n"
                "I'm a broadcast bot that can send messages to multiple groups.\n\n"
                "📝 **How to use:**\n"
                "1. Add me to your groups\n"
                "2. Use /start in each group to register it\n"
                "3. Use /broadcast to send messages\n"
                "4. Use /listgroups to see all registered groups\n"
                "5. Use /help for more information\n\n"
                "Let's get started! 🚀"
            )
    
    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Send help information"""
        help_text = """
📖 **Bot Commands:**

/start - Initialize the bot (use in groups to register them)
/broadcast - Send a broadcast message to selected groups
/listgroups - Show all groups where the bot is added
/help - Show this help message

📌 **How to set up:**
1. Add the bot to your groups
2. Make sure the bot has permission to send messages
3. Use /start command in each group to register it
4. Start broadcasting from private chat!

⚠️ **Note:** The /broadcast command only works in private chat with the bot.
        """
        await update.message.reply_text(help_text)
    
    async def list_groups(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """List all groups where the bot is added"""
        if not self.groups:
            await update.message.reply_text(
                "📭 No groups registered yet.\n"
                "Add me to groups and use /start in each group to register them."
            )
            return
        
        groups_list = "📋 **Registered Groups:**\n\n"
        for chat_id, info in self.groups.items():
            groups_list += f"• {info['title']}\n  ID: `{chat_id}`\n  Type: {info['type']}\n\n"
        
        await update.message.reply_text(groups_list, parse_mode='Markdown')
    
    async def broadcast_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Start the broadcast conversation"""
        chat_type = update.effective_chat.type
        
        # Only allow broadcast from private chat
        if chat_type != 'private':
            await update.message.reply_text(
                "⚠️ The /broadcast command can only be used in private chat with the bot."
            )
            return ConversationHandler.END
        
        if not self.groups:
            await update.message.reply_text(
                "📭 No groups registered yet.\n"
                "Add me to groups and use /start in each group first."
            )
            return ConversationHandler.END
        
        # Reset selected groups
        self.selected_groups.clear()
        
        # Create inline keyboard with groups
        keyboard = []
        for chat_id, info in self.groups.items():
            # Check mark for selected groups
            check = "✅" if chat_id in self.selected_groups else "☐"
            keyboard.append([
                InlineKeyboardButton(
                    f"{check} {info['title']}", 
                    callback_data=f"toggle_{chat_id}"
                )
            ])
        
        # Add control buttons
        keyboard.append([
            InlineKeyboardButton("✅ Select All", callback_data="select_all"),
            InlineKeyboardButton("❌ Deselect All", callback_data="deselect_all")
        ])
        keyboard.append([
            InlineKeyboardButton("📤 Continue", callback_data="continue"),
            InlineKeyboardButton("🚫 Cancel", callback_data="cancel")
        ])
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        await update.message.reply_text(
            "📢 **Broadcast Message**\n\n"
            "Select the groups you want to send the message to:",
            reply_markup=reply_markup
        )
        
        return SELECTING_GROUPS
    
    async def handle_group_selection(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle group selection callbacks"""
        query = update.callback_query
        await query.answer()
        
        data = query.data
        
        if data.startswith("toggle_"):
            chat_id = int(data.replace("toggle_", ""))
            if chat_id in self.selected_groups:
                self.selected_groups.remove(chat_id)
            else:
                self.selected_groups.add(chat_id)
        
        elif data == "select_all":
            self.selected_groups = set(self.groups.keys())
        
        elif data == "deselect_all":
            self.selected_groups.clear()
        
        elif data == "continue":
            if not self.selected_groups:
                await query.edit_message_text("⚠️ Please select at least one group.")
                return SELECTING_GROUPS
            
            # Store selected groups in context for later use
            context.user_data['selected_groups'] = self.selected_groups.copy()
            
            groups_text = "\n".join([
                f"• {self.groups[gid]['title']}" 
                for gid in self.selected_groups
            ])
            
            await query.edit_message_text(
                f"📝 **Selected groups:**\n{groups_text}\n\n"
                "Now send me the message you want to broadcast.\n"
                "You can send text, photos, videos, or documents.\n\n"
                "Send /cancel to abort."
            )
            return TYPING_MESSAGE
        
        elif data == "cancel":
            await query.edit_message_text("❌ Broadcast cancelled.")
            return ConversationHandler.END
        
        # Update the keyboard
        if data != "continue" and data != "cancel":
            keyboard = []
            for chat_id, info in self.groups.items():
                check = "✅" if chat_id in self.selected_groups else "☐"
                keyboard.append([
                    InlineKeyboardButton(
                        f"{check} {info['title']}", 
                        callback_data=f"toggle_{chat_id}"
                    )
                ])
            
            keyboard.append([
                InlineKeyboardButton("✅ Select All", callback_data="select_all"),
                InlineKeyboardButton("❌ Deselect All", callback_data="deselect_all")
            ])
            keyboard.append([
                InlineKeyboardButton("📤 Continue", callback_data="continue"),
                InlineKeyboardButton("🚫 Cancel", callback_data="cancel")
            ])
            
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            selected_count = len(self.selected_groups)
            total_count = len(self.groups)
            
            await query.edit_message_text(
                f"📢 **Broadcast Message**\n\n"
                f"Selected: {selected_count}/{total_count} groups\n\n"
                "Select the groups you want to send the message to:",
                reply_markup=reply_markup
            )
        
        return SELECTING_GROUPS
    
    async def broadcast_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Broadcast the message to selected groups"""
        selected_groups = context.user_data.get('selected_groups', set())
        
        if not selected_groups:
            await update.message.reply_text("⚠️ No groups selected.")
            return ConversationHandler.END
        
        # Prepare broadcast status message
        await update.message.reply_text(
            f"📤 Broadcasting to {len(selected_groups)} groups..."
        )
        
        success_count = 0
        failed_groups = []
        
        # Broadcast based on message type
        for chat_id in selected_groups:
            try:
                if update.message.text:
                    # Text message
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=update.message.text,
                        parse_mode='Markdown'
                    )
                elif update.message.photo:
                    # Photo message
                    await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=update.message.photo[-1].file_id,
                        caption=update.message.caption
                    )
                elif update.message.video:
                    # Video message
                    await context.bot.send_video(
                        chat_id=chat_id,
                        video=update.message.video.file_id,
                        caption=update.message.caption
                    )
                elif update.message.document:
                    # Document message
                    await context.bot.send_document(
                        chat_id=chat_id,
                        document=update.message.document.file_id,
                        caption=update.message.caption
                    )
                
                success_count += 1
                
            except Exception as e:
                logger.error(f"Failed to send to {chat_id}: {e}")
                failed_groups.append(self.groups.get(chat_id, {}).get('title', f'ID: {chat_id}'))
        
        # Send result summary
        result_message = f"✅ **Broadcast Complete**\n\n"
        result_message += f"📊 Successfully sent to {success_count}/{len(selected_groups)} groups\n"
        
        if failed_groups:
            result_message += f"\n❌ Failed groups:\n"
            for group in failed_groups:
                result_message += f"• {group}\n"
        
        await update.message.reply_text(result_message)
        
        return ConversationHandler.END
    
    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Cancel the broadcast operation"""
        await update.message.reply_text("❌ Broadcast cancelled.")
        return ConversationHandler.END
    
    async def handle_new_chat_members(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle when bot is added to a new group"""
        for member in update.message.new_chat_members:
            if member.id == context.bot.id:
                chat_id = update.effective_chat.id
                chat_title = update.effective_chat.title
                chat_type = update.effective_chat.type
                
                self.update_group_info(chat_id, chat_title, chat_type)
                
                await update.message.reply_text(
                    f"👋 Hello! I've been added to {chat_title}!\n\n"
                    "Use /start to complete the setup.\n"
                    "Then you can broadcast messages from private chat."
                )

def main():
    """Start the bot"""
    # Your bot token from BotFather
    TOKEN = "8287099992:AAEmDL_Prgjjy09jqLNcRpxlkKobLLzGIb8"
    
    # Create the bot instance
    bot = BroadcastBot(TOKEN)
    
    # Create the Application
    application = Application.builder().token(TOKEN).build()
    
    # Create conversation handler for broadcast
    broadcast_conv_handler = ConversationHandler(
        entry_points=[CommandHandler('broadcast', bot.broadcast_start)],
        states={
            SELECTING_GROUPS: [
                CallbackQueryHandler(bot.handle_group_selection)
            ],
            TYPING_MESSAGE: [
                MessageHandler(
                    filters.TEXT | filters.PHOTO | filters.VIDEO | filters.Document.ALL,
                    bot.broadcast_message
                )
            ]
        },
        fallbacks=[CommandHandler('cancel', bot.cancel)]
    )
    
    # Register handlers
    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("help", bot.help_command))
    application.add_handler(CommandHandler("listgroups", bot.list_groups))
    application.add_handler(broadcast_conv_handler)
    application.add_handler(
        MessageHandler(filters.StatusUpdate.NEW_CHAT_MEMBERS, bot.handle_new_chat_members)
    )
    
    # Run the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()