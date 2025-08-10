"""
Payout releaser for GroupGrow MVP
Releases payouts for eligible join tasks
"""
import logging
from datetime import datetime
from typing import List, Dict, Any
from celery import Task
from celery_app import celery_app
from database import get_database

logger = logging.getLogger(__name__)

class PayoutReleaserTask(Task):
    """Base task class for payout release with database connection"""
    
    def __init__(self):
        self.db = None
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=PayoutReleaserTask, name="background_jobs.payout_releaser.release_payouts")
def release_payouts(self):
    """Release payouts for eligible join tasks"""
    import asyncio
    return asyncio.run(self._release_payouts_async())

async def _release_payouts_async(self):
    """Async implementation of payout release"""
    try:
        db = await self.get_db()
        
        # Get eligible payouts
        query = """
        SELECT jt.*, c.reward_per_join, c.advertiser_id, c.title as campaign_title
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        WHERE jt.status = 'verified'
        AND jt.payout_eligible_at <= CURRENT_TIMESTAMP
        AND jt.payout_released_at IS NULL
        ORDER BY jt.payout_eligible_at
        LIMIT 100
        """
        
        eligible_payouts = await db.database.fetch_all(query)
        
        released_count = 0
        total_coins_released = 0
        
        for payout in eligible_payouts:
            try:
                # Create reward transaction
                transaction_id = await db.create_transaction(
                    user_id=payout['earner_id'],
                    transaction_type='join_reward',
                    amount=payout['reward_per_join'],
                    reference_id=payout['id'],
                    reference_type='join_task',
                    description=f"Campaign completion reward: {payout['campaign_title']} - {payout['reward_per_join']} coins"
                )
                
                # Mark payout as released
                await self._mark_payout_released(db, payout['id'])
                
                # Update campaign spent budget
                await self._update_campaign_budget(db, payout['campaign_id'], payout['reward_per_join'])
                
                released_count += 1
                total_coins_released += payout['reward_per_join']
                
                logger.info(f"Released payout for task {payout['id']}: {payout['reward_per_join']} coins to user {payout['earner_id']}")
                
            except Exception as e:
                logger.error(f"Failed to release payout for task {payout['id']}: {str(e)}")
        
        logger.info(f"Payout release completed: {released_count} payouts, {total_coins_released} total coins")
        return {"released_count": released_count, "total_coins": total_coins_released}
        
    except Exception as e:
        logger.error(f"Error in payout release: {str(e)}")
        raise

async def _mark_payout_released(self, db, task_id: int):
    """Mark join task payout as released"""
    query = """
    UPDATE join_tasks 
    SET payout_released_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    """
    await db.database.execute(query, task_id)

async def _update_campaign_budget(self, db, campaign_id: int, amount: int):
    """Update campaign spent budget"""
    query = """
    UPDATE campaigns 
    SET spent_budget = spent_budget + $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    """
    await db.database.execute(query, amount, campaign_id)

@celery_app.task(bind=True, base=PayoutReleaserTask, name="background_jobs.payout_releaser.release_single_payout")
def release_single_payout(self, task_id: int):
    """Release payout for a single join task"""
    import asyncio
    return asyncio.run(self._release_single_payout_async(task_id))

async def _release_single_payout_async(self, task_id: int):
    """Async implementation of single payout release"""
    try:
        db = await self.get_db()
        
        # Get task details
        query = """
        SELECT jt.*, c.reward_per_join, c.advertiser_id, c.title as campaign_title
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        WHERE jt.id = $1
        AND jt.status = 'verified'
        AND jt.payout_eligible_at <= CURRENT_TIMESTAMP
        AND jt.payout_released_at IS NULL
        """
        
        task = await db.database.fetch_one(query, task_id)
        
        if not task:
            logger.warning(f"Task {task_id} not eligible for payout")
            return {"status": "not_eligible", "message": "Task not eligible for payout"}
        
        # Create reward transaction
        transaction_id = await db.create_transaction(
            user_id=task['earner_id'],
            transaction_type='join_reward',
            amount=task['reward_per_join'],
            reference_id=task['id'],
            reference_type='join_task',
            description=f"Campaign completion reward: {task['campaign_title']} - {task['reward_per_join']} coins"
        )
        
        # Mark payout as released
        await self._mark_payout_released(db, task_id)
        
        # Update campaign spent budget
        await self._update_campaign_budget(db, task['campaign_id'], task['reward_per_join'])
        
        logger.info(f"Released single payout for task {task_id}: {task['reward_per_join']} coins")
        return {
            "status": "released", 
            "coins": task['reward_per_join'],
            "transaction_id": transaction_id
        }
        
    except Exception as e:
        logger.error(f"Error releasing single payout for task {task_id}: {str(e)}")
        raise

@celery_app.task(bind=True, base=PayoutReleaserTask, name="background_jobs.payout_releaser.check_campaign_completion")
def check_campaign_completion(self):
    """Check and complete campaigns that have exhausted their budget"""
    import asyncio
    return asyncio.run(self._check_campaign_completion_async())

async def _check_campaign_completion_async(self):
    """Async implementation of campaign completion check"""
    try:
        db = await self.get_db()
        
        # Find campaigns that should be completed
        query = """
        UPDATE campaigns 
        SET status = 'completed', updated_at = CURRENT_TIMESTAMP
        WHERE status = 'active' 
        AND (
            spent_budget >= total_budget 
            OR (max_participants IS NOT NULL AND current_participants >= max_participants)
        )
        RETURNING id, title, spent_budget, total_budget
        """
        
        completed_campaigns = await db.database.fetch_all(query)
        
        for campaign in completed_campaigns:
            logger.info(f"Auto-completed campaign {campaign['id']}: {campaign['title']} "
                       f"(spent: {campaign['spent_budget']}/{campaign['total_budget']})")
        
        return {"completed_campaigns": len(completed_campaigns)}
        
    except Exception as e:
        logger.error(f"Error checking campaign completion: {str(e)}")
        raise

@celery_app.task(bind=True, base=PayoutReleaserTask, name="background_jobs.payout_releaser.process_early_leavers")
def process_early_leavers(self):
    """Process users who left campaigns early"""
    import asyncio
    return asyncio.run(self._process_early_leavers_async())

async def _process_early_leavers_async(self):
    """Async implementation of early leaver processing"""
    try:
        db = await self.get_db()
        
        # Find tasks where users left early (status = 'left' but no payout)
        query = """
        SELECT jt.*, c.minimum_stay_days, c.title as campaign_title
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        WHERE jt.status = 'left'
        AND jt.joined_at IS NOT NULL
        AND jt.left_at IS NOT NULL
        AND jt.payout_released_at IS NULL
        AND (jt.left_at::timestamp - jt.joined_at::timestamp) < (c.minimum_stay_days || ' days')::interval
        """
        
        early_leavers = await db.database.fetch_all(query)
        
        processed_count = 0
        
        for task in early_leavers:
            try:
                # Log fraud incident for early leaving
                fraud_query = """
                INSERT INTO fraud_logs (user_id, fraud_type, description, severity, data)
                VALUES ($1, $2, $3, $4, $5)
                """
                
                joined_at = datetime.fromisoformat(task['joined_at'].replace('Z', '+00:00'))
                left_at = datetime.fromisoformat(task['left_at'].replace('Z', '+00:00'))
                time_stayed = left_at - joined_at
                
                await db.database.execute(
                    fraud_query,
                    task['earner_id'],
                    'early_leave',
                    f"User left campaign '{task['campaign_title']}' after {time_stayed.days} days "
                    f"(required: {task['minimum_stay_days']} days)",
                    'low',
                    {
                        'campaign_id': task['campaign_id'],
                        'time_stayed_days': time_stayed.days,
                        'required_days': task['minimum_stay_days'],
                        'task_id': task['id']
                    }
                )
                
                processed_count += 1
                
            except Exception as e:
                logger.error(f"Error processing early leaver task {task['id']}: {str(e)}")
        
        logger.info(f"Processed {processed_count} early leavers")
        return {"processed_count": processed_count}
        
    except Exception as e:
        logger.error(f"Error processing early leavers: {str(e)}")
        raise

