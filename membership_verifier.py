"""
Membership verifier for GroupGrow MVP
Verifies user memberships in Telegram groups
"""
import os
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any
from celery import Task
from celery_app import celery_app
from database import get_database
import httpx

logger = logging.getLogger(__name__)

class MembershipVerifierTask(Task):
    """Base task class for membership verification with database connection"""
    
    def __init__(self):
        self.db = None
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=MembershipVerifierTask, name="background_jobs.membership_verifier.verify_memberships")
def verify_memberships(self):
    """Verify user memberships in campaign groups"""
    import asyncio
    return asyncio.run(self._verify_memberships_async())

async def _verify_memberships_async(self):
    """Async implementation of membership verification"""
    try:
        db = await self.get_db()
        
        # Get join tasks that need verification
        query = """
        SELECT jt.*, c.telegram_group_id, u.telegram_id as user_telegram_id
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        JOIN users u ON jt.earner_id = u.id
        WHERE jt.status = 'pending'
        AND jt.created_at < CURRENT_TIMESTAMP - INTERVAL '5 minutes'
        ORDER BY jt.created_at
        LIMIT 50
        """
        
        tasks_to_verify = await db.database.fetch_all(query)
        
        verified_count = 0
        failed_count = 0
        
        for task in tasks_to_verify:
            try:
                is_member = await self._check_telegram_membership(
                    task['telegram_group_id'], 
                    task['user_telegram_id']
                )
                
                if is_member:
                    # User is a member, update status to joined
                    await self._update_task_status(db, task['id'], 'joined')
                    verified_count += 1
                    logger.info(f"Verified membership for task {task['id']}")
                else:
                    # User is not a member, check if task is old enough to mark as failed
                    task_age = datetime.utcnow() - task['created_at'].replace(tzinfo=None)
                    if task_age > timedelta(hours=1):  # Give users 1 hour to join
                        await self._update_task_status(db, task['id'], 'failed')
                        failed_count += 1
                        logger.info(f"Failed membership verification for task {task['id']} (timeout)")
                
            except Exception as e:
                logger.error(f"Error verifying membership for task {task['id']}: {str(e)}")
        
        logger.info(f"Membership verification completed: {verified_count} verified, {failed_count} failed")
        return {"verified": verified_count, "failed": failed_count}
        
    except Exception as e:
        logger.error(f"Error in membership verification: {str(e)}")
        raise

async def _check_telegram_membership(self, group_id: int, user_id: int) -> bool:
    """Check if user is a member of the Telegram group"""
    try:
        url = f"https://api.telegram.org/bot{self.bot_token}/getChatMember"
        params = {
            "chat_id": group_id,
            "user_id": user_id
        }
        
        async with httpx.AsyncClient() as client:
            response = await client.get(url, params=params)
            
        if response.status_code == 200:
            data = response.json()
            if data.get("ok"):
                member_status = data["result"]["status"]
                # Consider user as member if they are member, administrator, or creator
                return member_status in ["member", "administrator", "creator"]
        
        return False
        
    except Exception as e:
        logger.error(f"Error checking Telegram membership: {str(e)}")
        return False

async def _update_task_status(self, db, task_id: int, status: str):
    """Update join task status"""
    current_time = datetime.utcnow()
    
    if status == 'joined':
        query = """
        UPDATE join_tasks 
        SET status = $1, joined_at = $2, updated_at = CURRENT_TIMESTAMP
        WHERE id = $3
        """
        await db.database.execute(query, status, current_time, task_id)
        
        # Set payout eligibility date
        # Get campaign minimum stay days
        campaign_query = """
        SELECT c.minimum_stay_days, c.id as campaign_id
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        WHERE jt.id = $1
        """
        campaign_data = await db.database.fetch_one(campaign_query, task_id)
        
        if campaign_data:
            payout_date = current_time + timedelta(days=campaign_data['minimum_stay_days'])
            payout_query = """
            UPDATE join_tasks 
            SET payout_eligible_at = $1
            WHERE id = $2
            """
            await db.database.execute(payout_query, payout_date, task_id)
            
            # Update campaign participant count
            participant_query = """
            UPDATE campaigns 
            SET current_participants = current_participants + 1, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """
            await db.database.execute(participant_query, campaign_data['campaign_id'])
    
    else:
        query = """
        UPDATE join_tasks 
        SET status = $1, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2
        """
        await db.database.execute(query, status, task_id)

@celery_app.task(bind=True, base=MembershipVerifierTask, name="background_jobs.membership_verifier.cleanup_expired_tasks")
def cleanup_expired_tasks(self):
    """Clean up expired and stale tasks"""
    import asyncio
    return asyncio.run(self._cleanup_expired_tasks_async())

async def _cleanup_expired_tasks_async(self):
    """Async implementation of task cleanup"""
    try:
        db = await self.get_db()
        
        # Mark tasks as expired if they've been pending for too long (24 hours)
        expire_query = """
        UPDATE join_tasks 
        SET status = 'expired', updated_at = CURRENT_TIMESTAMP
        WHERE status = 'pending' 
        AND created_at < CURRENT_TIMESTAMP - INTERVAL '24 hours'
        """
        
        expired_count = await db.database.execute(expire_query)
        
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
        
        # Update campaign statistics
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
        
        logger.info(f"Cleanup completed: {expired_count} expired tasks, {completed_count} completed campaigns")
        return {"expired_tasks": expired_count, "completed_campaigns": completed_count}
        
    except Exception as e:
        logger.error(f"Error in task cleanup: {str(e)}")
        raise

@celery_app.task(bind=True, base=MembershipVerifierTask, name="background_jobs.membership_verifier.verify_single_membership")
def verify_single_membership(self, task_id: int):
    """Verify membership for a single join task"""
    import asyncio
    return asyncio.run(self._verify_single_membership_async(task_id))

async def _verify_single_membership_async(self, task_id: int):
    """Async implementation of single membership verification"""
    try:
        db = await self.get_db()
        
        # Get task details
        query = """
        SELECT jt.*, c.telegram_group_id, u.telegram_id as user_telegram_id
        FROM join_tasks jt
        JOIN campaigns c ON jt.campaign_id = c.id
        JOIN users u ON jt.earner_id = u.id
        WHERE jt.id = $1
        """
        
        task = await db.database.fetch_one(query, task_id)
        
        if not task:
            logger.error(f"Task {task_id} not found")
            return {"status": "error", "message": "Task not found"}
        
        if task['status'] != 'pending':
            logger.info(f"Task {task_id} is not pending (status: {task['status']})")
            return {"status": "skipped", "message": "Task not pending"}
        
        # Check membership
        is_member = await self._check_telegram_membership(
            task['telegram_group_id'], 
            task['user_telegram_id']
        )
        
        if is_member:
            await self._update_task_status(db, task_id, 'joined')
            logger.info(f"Verified membership for task {task_id}")
            return {"status": "verified", "is_member": True}
        else:
            logger.info(f"User not a member for task {task_id}")
            return {"status": "not_member", "is_member": False}
        
    except Exception as e:
        logger.error(f"Error verifying single membership for task {task_id}: {str(e)}")
        raise

