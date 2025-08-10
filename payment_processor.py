"""
Payment webhook processor for GroupGrow MVP
Handles payment confirmations and failures
"""
import os
import json
import logging
from typing import Dict, Any
from celery import Task
from celery_app import celery_app
from database import get_database

logger = logging.getLogger(__name__)

class PaymentProcessorTask(Task):
    """Base task class for payment processing with database connection"""
    
    def __init__(self):
        self.db = None
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=PaymentProcessorTask, name="background_jobs.payment_processor.process_stripe_webhook")
def process_stripe_webhook(self, event_data: Dict[str, Any]):
    """Process Stripe webhook event"""
    import asyncio
    return asyncio.run(self._process_stripe_webhook_async(event_data))

async def _process_stripe_webhook_async(self, event_data: Dict[str, Any]):
    """Async implementation of Stripe webhook processing"""
    try:
        db = await self.get_db()
        event_type = event_data.get("type")
        
        if event_type == "payment_intent.succeeded":
            payment_intent = event_data["data"]["object"]
            await self._handle_stripe_success(db, payment_intent)
            
        elif event_type == "payment_intent.payment_failed":
            payment_intent = event_data["data"]["object"]
            await self._handle_stripe_failure(db, payment_intent)
            
        logger.info(f"Processed Stripe webhook: {event_type}")
        return {"status": "success", "event_type": event_type}
        
    except Exception as e:
        logger.error(f"Error processing Stripe webhook: {str(e)}")
        raise

async def _handle_stripe_success(self, db, payment_intent: Dict[str, Any]):
    """Handle successful Stripe payment"""
    payment_id = payment_intent["metadata"].get("payment_id")
    if not payment_id:
        logger.error("No payment_id in Stripe webhook metadata")
        return
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'completed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2 AND status = 'pending'
    RETURNING *
    """
    payment = await db.database.fetch_one(
        update_query, 
        json.dumps(payment_intent), 
        int(payment_id)
    )
    
    if payment:
        # Add coins to user's balance
        await db.create_transaction(
            user_id=payment["user_id"],
            transaction_type="coin_purchase",
            amount=payment["coins_purchased"],
            reference_id=payment["id"],
            reference_type="payment",
            description=f"Coin purchase via Stripe: {payment['coins_purchased']} coins"
        )
        
        logger.info(f"Stripe payment {payment_id} processed successfully")
    else:
        logger.warning(f"Stripe payment {payment_id} not found or already processed")

async def _handle_stripe_failure(self, db, payment_intent: Dict[str, Any]):
    """Handle failed Stripe payment"""
    payment_id = payment_intent["metadata"].get("payment_id")
    if not payment_id:
        logger.error("No payment_id in Stripe webhook metadata")
        return
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'failed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    """
    await db.database.execute(
        update_query, 
        json.dumps(payment_intent), 
        int(payment_id)
    )
    
    logger.info(f"Stripe payment {payment_id} marked as failed")

@celery_app.task(bind=True, base=PaymentProcessorTask, name="background_jobs.payment_processor.process_paypal_webhook")
def process_paypal_webhook(self, event_data: Dict[str, Any]):
    """Process PayPal webhook event"""
    import asyncio
    return asyncio.run(self._process_paypal_webhook_async(event_data))

async def _process_paypal_webhook_async(self, event_data: Dict[str, Any]):
    """Async implementation of PayPal webhook processing"""
    try:
        db = await self.get_db()
        event_type = event_data.get("event_type")
        
        if event_type == "CHECKOUT.ORDER.APPROVED":
            order = event_data["resource"]
            await self._handle_paypal_success(db, order)
            
        elif event_type == "CHECKOUT.ORDER.CANCELLED":
            order = event_data["resource"]
            await self._handle_paypal_failure(db, order)
            
        logger.info(f"Processed PayPal webhook: {event_type}")
        return {"status": "success", "event_type": event_type}
        
    except Exception as e:
        logger.error(f"Error processing PayPal webhook: {str(e)}")
        raise

async def _handle_paypal_success(self, db, order: Dict[str, Any]):
    """Handle successful PayPal payment"""
    order_id = order.get("id")
    if not order_id:
        logger.error("No order ID in PayPal webhook")
        return
    
    # Find payment by PayPal order ID
    payment_query = "SELECT * FROM payments WHERE provider_payment_id = $1 AND status = 'pending'"
    payment = await db.database.fetch_one(payment_query, order_id)
    
    if payment:
        # Update payment status
        update_query = """
        UPDATE payments 
        SET status = 'completed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2
        """
        await db.database.execute(
            update_query, 
            json.dumps(order), 
            payment["id"]
        )
        
        # Add coins to user's balance
        await db.create_transaction(
            user_id=payment["user_id"],
            transaction_type="coin_purchase",
            amount=payment["coins_purchased"],
            reference_id=payment["id"],
            reference_type="payment",
            description=f"Coin purchase via PayPal: {payment['coins_purchased']} coins"
        )
        
        logger.info(f"PayPal payment {order_id} processed successfully")
    else:
        logger.warning(f"PayPal payment {order_id} not found or already processed")

async def _handle_paypal_failure(self, db, order: Dict[str, Any]):
    """Handle failed PayPal payment"""
    order_id = order.get("id")
    if not order_id:
        logger.error("No order ID in PayPal webhook")
        return
    
    # Find payment by PayPal order ID
    payment_query = "SELECT * FROM payments WHERE provider_payment_id = $1"
    payment = await db.database.fetch_one(payment_query, order_id)
    
    if payment:
        # Update payment status
        update_query = """
        UPDATE payments 
        SET status = 'failed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2
        """
        await db.database.execute(
            update_query, 
            json.dumps(order), 
            payment["id"]
        )
        
        logger.info(f"PayPal payment {order_id} marked as failed")

@celery_app.task(bind=True, base=PaymentProcessorTask, name="background_jobs.payment_processor.process_coinbase_webhook")
def process_coinbase_webhook(self, event_data: Dict[str, Any]):
    """Process Coinbase Commerce webhook event"""
    import asyncio
    return asyncio.run(self._process_coinbase_webhook_async(event_data))

async def _process_coinbase_webhook_async(self, event_data: Dict[str, Any]):
    """Async implementation of Coinbase webhook processing"""
    try:
        db = await self.get_db()
        event_type = event_data.get("type")
        
        if event_type == "charge:confirmed":
            charge = event_data["data"]
            await self._handle_coinbase_success(db, charge)
            
        elif event_type == "charge:failed":
            charge = event_data["data"]
            await self._handle_coinbase_failure(db, charge)
            
        logger.info(f"Processed Coinbase webhook: {event_type}")
        return {"status": "success", "event_type": event_type}
        
    except Exception as e:
        logger.error(f"Error processing Coinbase webhook: {str(e)}")
        raise

async def _handle_coinbase_success(self, db, charge: Dict[str, Any]):
    """Handle successful Coinbase payment"""
    payment_id = charge.get("metadata", {}).get("payment_id")
    if not payment_id:
        logger.error("No payment_id in Coinbase webhook metadata")
        return
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'completed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2 AND status = 'pending'
    RETURNING *
    """
    payment = await db.database.fetch_one(
        update_query, 
        json.dumps(charge), 
        int(payment_id)
    )
    
    if payment:
        # Add coins to user's balance
        await db.create_transaction(
            user_id=payment["user_id"],
            transaction_type="coin_purchase",
            amount=payment["coins_purchased"],
            reference_id=payment["id"],
            reference_type="payment",
            description=f"Coin purchase via Coinbase: {payment['coins_purchased']} coins"
        )
        
        logger.info(f"Coinbase payment {payment_id} processed successfully")
    else:
        logger.warning(f"Coinbase payment {payment_id} not found or already processed")

async def _handle_coinbase_failure(self, db, charge: Dict[str, Any]):
    """Handle failed Coinbase payment"""
    payment_id = charge.get("metadata", {}).get("payment_id")
    if not payment_id:
        logger.error("No payment_id in Coinbase webhook metadata")
        return
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'failed', webhook_data = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    """
    await db.database.execute(
        update_query, 
        json.dumps(charge), 
        int(payment_id)
    )
    
    logger.info(f"Coinbase payment {payment_id} marked as failed")

