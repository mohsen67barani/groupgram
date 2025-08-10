"""
Bot handlers for GroupGrow MVP
"""
import os
from datetime import datetime, timedelta
from typing import Optional
from aiogram import Router, F
from aiogram.types import Message, ChatMemberUpdated, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.filters import Command, ChatMemberUpdatedFilter
from aiogram.enums import ChatMemberStatus
from database import get_bot_database
import logging

logger = logging.getLogger(__name__)

router = Router()

@router.message(Command("start"))
async def start_command(message: Message):
    """Handle /start command"""
    db = get_bot_database()
    
    # Create or update user
    user = await db.create_or_update_user(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        last_name=message.from_user.last_name
    )
    
    welcome_text = f"""
🎉 Welcome to GroupGrow, {message.from_user.first_name}!

GroupGrow is a platform where:
• 📢 **Advertisers** can promote their Telegram groups/channels by rewarding users with coins
• 💰 **Earners** can join groups and earn coins that can be withdrawn as real money

**Getting Started:**
1. Choose your role: Advertiser or Earner
2. If you're an Advertiser: Buy coins → Create campaigns → Reward members
3. If you're an Earner: Join campaigns → Stay in groups → Earn coins → Withdraw money

**Important Rules:**
• Stay in groups for the minimum required time to earn rewards
• Leaving early may result in no payment
• Fraudulent activity will result in account suspension

Use our web app to manage your account: {os.getenv('FRONTEND_URL', 'https://groupgrow.app')}

Type /help for more commands or /campaigns to see available earning opportunities!
    """
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Open Web App", url=os.getenv('FRONTEND_URL', 'https://groupgrow.app'))],
        [InlineKeyboardButton(text="💼 View Campaigns", callback_data="view_campaigns")],
        [InlineKeyboardButton(text="❓ Help", callback_data="help")]
    ])
    
    await message.answer(welcome_text, reply_markup=keyboard)

@router.message(Command("help"))
async def help_command(message: Message):
    """Handle /help command"""
    help_text = """
🤖 **GroupGrow Bot Commands:**

**/start** - Welcome message and setup
**/help** - Show this help message
**/campaigns** - View available earning campaigns
**/balance** - Check your coin balance (use web app)
**/profile** - View your profile (use web app)

**How it works:**
1. **For Earners:** Join campaigns, stay in groups for required time, earn coins
2. **For Advertisers:** Create campaigns, set rewards, grow your community

**Web App Features:**
• Complete campaign management
• Detailed analytics
• Withdrawal processing
• Payment integration

**Support:**
If you need help, contact @groupgrow_support

**Web App:** {os.getenv('FRONTEND_URL', 'https://groupgrow.app')}
    """
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Open Web App", url=os.getenv('FRONTEND_URL', 'https://groupgrow.app'))]
    ])
    
    await message.answer(help_text, reply_markup=keyboard)

@router.message(Command("campaigns"))
async def campaigns_command(message: Message):
    """Handle /campaigns command"""
    db = get_bot_database()
    
    # Get user
    user = await db.get_user_by_telegram_id(message.from_user.id)
    if not user:
        await message.answer("Please use /start first to register!")
        return
    
    # Get active campaigns
    campaigns = await db.get_active_campaigns()
    
    if not campaigns:
        await message.answer("No active campaigns available right now. Check back later!")
        return
    
    campaigns_text = "🎯 **Available Campaigns:**\n\n"
    
    for campaign in campaigns[:5]:  # Show top 5 campaigns
        campaigns_text += f"**{campaign['title']}**\n"
        campaigns_text += f"💰 Reward: {campaign['reward_per_join']} coins\n"
        campaigns_text += f"⏱ Minimum stay: {campaign['minimum_stay_days']} days\n"
        campaigns_text += f"👥 Participants: {campaign['current_participants']}"
        if campaign['max_participants']:
            campaigns_text += f"/{campaign['max_participants']}"
        campaigns_text += "\n\n"
    
    campaigns_text += f"Use the web app to join campaigns: {os.getenv('FRONTEND_URL', 'https://groupgrow.app')}"
    
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🌐 Join Campaigns", url=os.getenv('FRONTEND_URL', 'https://groupgrow.app'))]
    ])
    
    await message.answer(campaigns_text, reply_markup=keyboard)

@router.chat_member(ChatMemberUpdatedFilter(member_status_changed=True))
async def chat_member_updated(event: ChatMemberUpdated):
    """Handle chat member updates (joins/leaves)"""
    db = get_bot_database()
    
    # Get campaign for this group
    campaign = await db.get_campaign_by_group_id(event.chat.id)
    if not campaign:
        return  # Not a monitored group
    
    user_id = event.new_chat_member.user.id
    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status
    
    # Get user from database
    user = await db.get_user_by_telegram_id(user_id)
    if not user:
        return  # User not registered
    
    # Get existing join task
    join_task = await db.get_join_task(campaign['id'], user['id'])
    if not join_task:
        return  # No join task for this user
    
    current_time = datetime.utcnow()
    
    # Handle user joining
    if (old_status in [ChatMemberStatus.LEFT, ChatMemberStatus.KICKED] and 
        new_status in [ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR]):
        
        logger.info(f"User {user_id} joined group {event.chat.id} for campaign {campaign['id']}")
        
        # Update join task status
        await db.update_join_task_status(
            join_task['id'], 
            'joined', 
            joined_at=current_time.isoformat()
        )
        
        # Calculate payout eligibility date
        payout_date = current_time + timedelta(days=campaign['minimum_stay_days'])
        
        # Update payout eligibility
        query = """
        UPDATE join_tasks 
        SET payout_eligible_at = $1, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2
        """
        await db.database.execute(query, payout_date, join_task['id'])
        
        # Update campaign participant count
        await db.update_campaign_participants(campaign['id'], 1)
        
        # Send confirmation message to user
        try:
            await event.bot.send_message(
                user_id,
                f"✅ **Join Confirmed!**\n\n"
                f"You've successfully joined: **{campaign['title']}**\n"
                f"💰 Reward: {campaign['reward_per_join']} coins\n"
                f"⏱ Stay until: {payout_date.strftime('%Y-%m-%d %H:%M')} UTC\n\n"
                f"Your coins will be automatically credited after the minimum stay period!"
            )
        except Exception as e:
            logger.error(f"Failed to send join confirmation to user {user_id}: {e}")
    
    # Handle user leaving
    elif (old_status in [ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR] and 
          new_status in [ChatMemberStatus.LEFT, ChatMemberStatus.KICKED]):
        
        logger.info(f"User {user_id} left group {event.chat.id} for campaign {campaign['id']}")
        
        # Check if user left before minimum stay period
        if join_task['joined_at']:
            joined_at = datetime.fromisoformat(join_task['joined_at'].replace('Z', '+00:00'))
            time_stayed = current_time - joined_at
            minimum_stay = timedelta(days=campaign['minimum_stay_days'])
            
            if time_stayed < minimum_stay:
                # User left early - mark as left, no payout
                await db.update_join_task_status(
                    join_task['id'], 
                    'left', 
                    left_at=current_time.isoformat()
                )
                
                # Log potential fraud
                await db.log_fraud_incident(
                    user['id'],
                    'early_leave',
                    f"User left campaign {campaign['id']} after {time_stayed.days} days (required: {campaign['minimum_stay_days']} days)",
                    'low',
                    {
                        'campaign_id': campaign['id'],
                        'time_stayed_days': time_stayed.days,
                        'required_days': campaign['minimum_stay_days']
                    }
                )
                
                # Send notification to user
                try:
                    await event.bot.send_message(
                        user_id,
                        f"❌ **Early Leave Detected**\n\n"
                        f"You left **{campaign['title']}** before the minimum stay period.\n"
                        f"⏱ Required: {campaign['minimum_stay_days']} days\n"
                        f"⏱ Stayed: {time_stayed.days} days\n\n"
                        f"💔 No coins will be awarded for this campaign."
                    )
                except Exception as e:
                    logger.error(f"Failed to send early leave notification to user {user_id}: {e}")
            else:
                # User stayed long enough - mark as verified for payout
                await db.update_join_task_status(
                    join_task['id'], 
                    'verified', 
                    left_at=current_time.isoformat()
                )
        
        # Update campaign participant count
        await db.update_campaign_participants(campaign['id'], -1)

@router.callback_query(F.data == "view_campaigns")
async def view_campaigns_callback(callback):
    """Handle view campaigns callback"""
    await campaigns_command(callback.message)
    await callback.answer()

@router.callback_query(F.data == "help")
async def help_callback(callback):
    """Handle help callback"""
    await help_command(callback.message)
    await callback.answer()

@router.message()
async def handle_other_messages(message: Message):
    """Handle other messages"""
    if message.chat.type == "private":
        await message.answer(
            "👋 Hi! Use /start to get started or /help for available commands.\n\n"
            f"For full features, visit our web app: {os.getenv('FRONTEND_URL', 'https://groupgrow.app')}"
        )

