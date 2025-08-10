"""
Background tasks for GroupGrow Bot
"""
import asyncio
import logging
from datetime import datetime, timedelta
from database import get_bot_database

logger = logging.getLogger(__name__)

async def process_eligible_payouts():
    """Process payouts for eligible join tasks"""
    db = get_bot_database()
    
    try:
        # Get eligible payouts
        eligible_payouts = await db.get_eligible_payouts()
        
        for payout in eligible_payouts:
            try:
                # Create reward transaction
                transaction_id = await db.create_transaction(
                    user_id=payout['earner_id'],
                    transaction_type='join_reward',
                    amount=payout['reward_per_join'],
                    reference_id=payout['id'],
                    reference_type='join_task',
                    description=f"Campaign completion reward: {payout['reward_per_join']} coins"
                )
                
                # Mark payout as released
                await db.mark_payout_released(payout['id'])
                
                logger.info(f"Processed payout for task {payout['id']}: {payout['reward_per_join']} coins to user {payout['earner_id']}")
                
                # Update campaign spent budget
                update_query = """
                UPDATE campaigns 
                SET spent_budget = spent_budget + $1, updated_at = CURRENT_TIMESTAMP
                WHERE id = $2
                """
                await db.database.execute(update_query, payout['reward_per_join'], payout['campaign_id'])
                
            except Exception as e:
                logger.error(f"Failed to process payout for task {payout['id']}: {e}")
        
        if eligible_payouts:
            logger.info(f"Processed {len(eligible_payouts)} payouts")
            
    except Exception as e:
        logger.error(f"Error processing payouts: {e}")

async def detect_fraud_patterns():
    """Detect potential fraud patterns"""
    db = get_bot_database()
    
    try:
        # Detect users with multiple quick joins/leaves
        rapid_join_leave_query = """
        SELECT earner_id, COUNT(*) as rapid_leaves
        FROM join_tasks 
        WHERE status = 'left' 
        AND joined_at IS NOT NULL 
        AND left_at IS NOT NULL
        AND (left_at::timestamp - joined_at::timestamp) < INTERVAL '1 hour'
        AND created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours'
        GROUP BY earner_id
        HAVING COUNT(*) >= 3
        """
        
        rapid_leavers = await db.database.fetch_all(rapid_join_leave_query)
        
        for user_data in rapid_leavers:
            await db.log_fraud_incident(
                user_data['earner_id'],
                'rapid_join_leave',
                f"User performed {user_data['rapid_leaves']} rapid join/leave actions in 24 hours",
                'high',
                {'rapid_leaves_count': user_data['rapid_leaves']}
            )
            
            logger.warning(f"Fraud detected: User {user_data['earner_id']} rapid join/leave pattern")
        
        # Detect users joining multiple campaigns simultaneously
        simultaneous_joins_query = """
        SELECT earner_id, COUNT(DISTINCT campaign_id) as campaign_count
        FROM join_tasks 
        WHERE status IN ('pending', 'joined')
        AND created_at > CURRENT_TIMESTAMP - INTERVAL '1 hour'
        GROUP BY earner_id
        HAVING COUNT(DISTINCT campaign_id) >= 5
        """
        
        mass_joiners = await db.database.fetch_all(simultaneous_joins_query)
        
        for user_data in mass_joiners:
            await db.log_fraud_incident(
                user_data['earner_id'],
                'mass_campaign_joining',
                f"User joined {user_data['campaign_count']} campaigns simultaneously",
                'medium',
                {'campaigns_joined': user_data['campaign_count']}
            )
            
            logger.warning(f"Fraud detected: User {user_data['earner_id']} mass joining pattern")
            
    except Exception as e:
        logger.error(f"Error detecting fraud patterns: {e}")

async def cleanup_expired_tasks():
    """Clean up expired and stale tasks"""
    db = get_bot_database()
    
    try:
        # Mark tasks as expired if they've been pending for too long (24 hours)
        expire_query = """
        UPDATE join_tasks 
        SET status = 'expired', updated_at = CURRENT_TIMESTAMP
        WHERE status = 'pending' 
        AND created_at < CURRENT_TIMESTAMP - INTERVAL '24 hours'
        """
        
        expired_count = await db.database.execute(expire_query)
        
        if expired_count:
            logger.info(f"Expired {expired_count} stale join tasks")
            
        # Complete campaigns that have reached their budget or participant limits
        complete_campaigns_query = """
        UPDATE campaigns 
        SET status = 'completed', updated_at = CURRENT_TIMESTAMP
        WHERE status = 'active' 
        AND (
            spent_budget >= total_budget 
            OR (max_participants IS NOT NULL AND current_participants >= max_participants)
        )
        """
        
        completed_count = await db.database.execute(complete_campaigns_query)
        
        if completed_count:
            logger.info(f"Auto-completed {completed_count} campaigns")
            
    except Exception as e:
        logger.error(f"Error cleaning up tasks: {e}")

async def update_campaign_stats():
    """Update campaign statistics"""
    db = get_bot_database()
    
    try:
        # Update participant counts based on actual join tasks
        update_stats_query = """
        UPDATE campaigns 
        SET current_participants = (
            SELECT COUNT(*) 
            FROM join_tasks 
            WHERE campaign_id = campaigns.id 
            AND status IN ('joined', 'verified')
        ),
        updated_at = CURRENT_TIMESTAMP
        WHERE status = 'active'
        """
        
        await db.database.execute(update_stats_query)
        logger.info("Updated campaign statistics")
        
    except Exception as e:
        logger.error(f"Error updating campaign stats: {e}")

async def background_worker():
    """Main background worker loop"""
    logger.info("Background worker started")
    
    while True:
        try:
            # Run tasks every 5 minutes
            await asyncio.gather(
                process_eligible_payouts(),
                detect_fraud_patterns(),
                cleanup_expired_tasks(),
                update_campaign_stats()
            )
            
            # Wait 5 minutes before next cycle
            await asyncio.sleep(300)
            
        except Exception as e:
            logger.error(f"Background worker error: {e}")
            await asyncio.sleep(60)  # Wait 1 minute on error

async def start_background_tasks():
    """Start all background tasks"""
    # Start the main background worker
    asyncio.create_task(background_worker())
    logger.info("Background tasks started")

