"""
Refund processor for GroupGrow MVP
Handles refunds for various scenarios
"""
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, List
from celery import Task
from celery_app import celery_app
from database import get_database

logger = logging.getLogger(__name__)

class RefundProcessorTask(Task):
    """Base task class for refund processing with database connection"""
    
    def __init__(self):
        self.db = None
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=RefundProcessorTask, name="background_jobs.refund_processor.process_campaign_refunds")
def process_campaign_refunds(self):
    """Process refunds for cancelled campaigns"""
    import asyncio
    return asyncio.run(self._process_campaign_refunds_async())

async def _process_campaign_refunds_async(self):
    """Async implementation of campaign refund processing"""
    try:
        db = await self.get_db()
        
        # Find cancelled campaigns that need refunds
        query = """
        SELECT c.*, 
               (c.total_budget - c.spent_budget) as refund_amount,
               COUNT(t.id) as existing_refunds
        FROM campaigns c
        LEFT JOIN transactions t ON c.id = t.reference_id 
            AND t.reference_type = 'campaign' 
            AND t.transaction_type = 'refund'
        WHERE c.status = 'cancelled'
        AND c.total_budget > c.spent_budget
        GROUP BY c.id
        HAVING COUNT(t.id) = 0
        """
        
        campaigns_needing_refunds = await db.database.fetch_all(query)
        
        refunded_count = 0
        total_refunded = 0
        
        for campaign in campaigns_needing_refunds:
            try:
                refund_amount = campaign['refund_amount']
                
                if refund_amount > 0:
                    # Create refund transaction
                    transaction_id = await db.create_transaction(
                        user_id=campaign['advertiser_id'],
                        transaction_type='refund',
                        amount=refund_amount,
                        reference_id=campaign['id'],
                        reference_type='campaign',
                        description=f"Refund for cancelled campaign: {campaign['title']} - {refund_amount} coins"
                    )
                    
                    refunded_count += 1
                    total_refunded += refund_amount
                    
                    logger.info(f"Refunded {refund_amount} coins for cancelled campaign {campaign['id']}")
                
            except Exception as e:
                logger.error(f"Error refunding campaign {campaign['id']}: {str(e)}")
        
        logger.info(f"Campaign refunds completed: {refunded_count} campaigns, {total_refunded} total coins")
        return {"refunded_campaigns": refunded_count, "total_coins": total_refunded}
        
    except Exception as e:
        logger.error(f"Error processing campaign refunds: {str(e)}")
        raise

@celery_app.task(bind=True, base=RefundProcessorTask, name="background_jobs.refund_processor.process_payment_refunds")
def process_payment_refunds(self):
    """Process refunds for failed payments"""
    import asyncio
    return asyncio.run(self._process_payment_refunds_async())

async def _process_payment_refunds_async(self):
    """Async implementation of payment refund processing"""
    try:
        db = await self.get_db()
        
        # Find failed payments that resulted in coin credits but should be refunded
        query = """
        SELECT p.*, t.id as transaction_id, t.amount as credited_coins
        FROM payments p
        JOIN transactions t ON p.id = t.reference_id 
            AND t.reference_type = 'payment' 
            AND t.transaction_type = 'coin_purchase'
        WHERE p.status = 'failed'
        AND t.status = 'completed'
        AND NOT EXISTS (
            SELECT 1 FROM transactions t2 
            WHERE t2.reference_id = p.id 
            AND t2.reference_type = 'payment' 
            AND t2.transaction_type = 'refund'
        )
        """
        
        failed_payments_with_credits = await db.database.fetch_all(query)
        
        refunded_count = 0
        total_refunded = 0
        
        for payment in failed_payments_with_credits:
            try:
                # Create refund transaction (negative amount to deduct coins)
                transaction_id = await db.create_transaction(
                    user_id=payment['user_id'],
                    transaction_type='refund',
                    amount=-payment['credited_coins'],
                    reference_id=payment['id'],
                    reference_type='payment',
                    description=f"Refund for failed payment: -{payment['credited_coins']} coins"
                )
                
                refunded_count += 1
                total_refunded += payment['credited_coins']
                
                logger.info(f"Refunded {payment['credited_coins']} coins for failed payment {payment['id']}")
                
            except Exception as e:
                logger.error(f"Error refunding failed payment {payment['id']}: {str(e)}")
        
        logger.info(f"Payment refunds completed: {refunded_count} payments, {total_refunded} total coins")
        return {"refunded_payments": refunded_count, "total_coins": total_refunded}
        
    except Exception as e:
        logger.error(f"Error processing payment refunds: {str(e)}")
        raise

@celery_app.task(bind=True, base=RefundProcessorTask, name="background_jobs.refund_processor.process_fraud_refunds")
def process_fraud_refunds(self):
    """Process refunds for fraud-related incidents"""
    import asyncio
    return asyncio.run(self._process_fraud_refunds_async())

async def _process_fraud_refunds_async(self):
    """Async implementation of fraud refund processing"""
    try:
        db = await self.get_db()
        
        # Find campaigns affected by fraudulent users
        query = """
        SELECT DISTINCT c.id as campaign_id, c.advertiser_id, c.title,
               COUNT(jt.id) as fraud_tasks,
               SUM(c.reward_per_join) as fraud_amount
        FROM campaigns c
        JOIN join_tasks jt ON c.id = jt.campaign_id
        JOIN fraud_logs fl ON jt.earner_id = fl.user_id
        WHERE fl.severity = 'high'
        AND fl.created_at > CURRENT_TIMESTAMP - INTERVAL '7 days'
        AND jt.status IN ('verified', 'left')
        AND jt.payout_released_at IS NOT NULL
        AND NOT EXISTS (
            SELECT 1 FROM transactions t 
            WHERE t.reference_id = c.id 
            AND t.reference_type = 'campaign'
            AND t.transaction_type = 'refund'
            AND t.description LIKE '%fraud%'
        )
        GROUP BY c.id, c.advertiser_id, c.title
        HAVING COUNT(jt.id) >= 3
        """
        
        fraud_affected_campaigns = await db.database.fetch_all(query)
        
        refunded_count = 0
        total_refunded = 0
        
        for campaign in fraud_affected_campaigns:
            try:
                # Refund advertiser for fraudulent activities
                refund_amount = min(campaign['fraud_amount'], campaign['fraud_amount'] // 2)  # Partial refund
                
                if refund_amount > 0:
                    transaction_id = await db.create_transaction(
                        user_id=campaign['advertiser_id'],
                        transaction_type='refund',
                        amount=refund_amount,
                        reference_id=campaign['campaign_id'],
                        reference_type='campaign',
                        description=f"Fraud compensation refund for campaign: {campaign['title']} - {refund_amount} coins"
                    )
                    
                    refunded_count += 1
                    total_refunded += refund_amount
                    
                    logger.info(f"Fraud refund: {refund_amount} coins for campaign {campaign['campaign_id']}")
                
            except Exception as e:
                logger.error(f"Error processing fraud refund for campaign {campaign['campaign_id']}: {str(e)}")
        
        logger.info(f"Fraud refunds completed: {refunded_count} campaigns, {total_refunded} total coins")
        return {"refunded_campaigns": refunded_count, "total_coins": total_refunded}
        
    except Exception as e:
        logger.error(f"Error processing fraud refunds: {str(e)}")
        raise

@celery_app.task(bind=True, base=RefundProcessorTask, name="background_jobs.refund_processor.process_expired_campaign_refunds")
def process_expired_campaign_refunds(self):
    """Process refunds for expired campaigns with unused budget"""
    import asyncio
    return asyncio.run(self._process_expired_campaign_refunds_async())

async def _process_expired_campaign_refunds_async(self):
    """Async implementation of expired campaign refund processing"""
    try:
        db = await self.get_db()
        
        # Find campaigns that have been inactive for a long time with unused budget
        query = """
        SELECT c.*, 
               (c.total_budget - c.spent_budget) as unused_budget,
               COUNT(t.id) as existing_refunds
        FROM campaigns c
        LEFT JOIN transactions t ON c.id = t.reference_id 
            AND t.reference_type = 'campaign' 
            AND t.transaction_type = 'refund'
            AND t.description LIKE '%unused budget%'
        WHERE c.status IN ('paused', 'draft')
        AND c.updated_at < CURRENT_TIMESTAMP - INTERVAL '30 days'
        AND c.total_budget > c.spent_budget
        GROUP BY c.id
        HAVING COUNT(t.id) = 0
        """
        
        expired_campaigns = await db.database.fetch_all(query)
        
        refunded_count = 0
        total_refunded = 0
        
        for campaign in expired_campaigns:
            try:
                unused_budget = campaign['unused_budget']
                
                if unused_budget > 0:
                    # Create refund transaction
                    transaction_id = await db.create_transaction(
                        user_id=campaign['advertiser_id'],
                        transaction_type='refund',
                        amount=unused_budget,
                        reference_id=campaign['id'],
                        reference_type='campaign',
                        description=f"Unused budget refund for expired campaign: {campaign['title']} - {unused_budget} coins"
                    )
                    
                    # Update campaign status to completed
                    update_query = """
                    UPDATE campaigns 
                    SET status = 'completed', updated_at = CURRENT_TIMESTAMP
                    WHERE id = $1
                    """
                    await db.database.execute(update_query, campaign['id'])
                    
                    refunded_count += 1
                    total_refunded += unused_budget
                    
                    logger.info(f"Expired campaign refund: {unused_budget} coins for campaign {campaign['id']}")
                
            except Exception as e:
                logger.error(f"Error refunding expired campaign {campaign['id']}: {str(e)}")
        
        logger.info(f"Expired campaign refunds completed: {refunded_count} campaigns, {total_refunded} total coins")
        return {"refunded_campaigns": refunded_count, "total_coins": total_refunded}
        
    except Exception as e:
        logger.error(f"Error processing expired campaign refunds: {str(e)}")
        raise

@celery_app.task(bind=True, base=RefundProcessorTask, name="background_jobs.refund_processor.process_single_refund")
def process_single_refund(self, refund_type: str, reference_id: int, user_id: int, 
                         amount: int, reason: str):
    """Process a single manual refund"""
    import asyncio
    return asyncio.run(self._process_single_refund_async(refund_type, reference_id, user_id, amount, reason))

async def _process_single_refund_async(self, refund_type: str, reference_id: int, 
                                     user_id: int, amount: int, reason: str):
    """Async implementation of single refund processing"""
    try:
        db = await self.get_db()
        
        # Create refund transaction
        transaction_id = await db.create_transaction(
            user_id=user_id,
            transaction_type='refund',
            amount=amount,
            reference_id=reference_id,
            reference_type=refund_type,
            description=f"Manual refund: {reason} - {amount} coins"
        )
        
        logger.info(f"Manual refund processed: {amount} coins for user {user_id}, reason: {reason}")
        return {
            "status": "completed",
            "transaction_id": transaction_id,
            "amount": amount,
            "user_id": user_id
        }
        
    except Exception as e:
        logger.error(f"Error processing manual refund: {str(e)}")
        raise

