"""
Withdrawal processor for GroupGrow MVP
Processes withdrawal requests to external payment systems
"""
import os
import logging
from decimal import Decimal
from typing import Dict, Any, List
from celery import Task
from celery_app import celery_app
from database import get_database
import requests
import json

logger = logging.getLogger(__name__)

class WithdrawalProcessorTask(Task):
    """Base task class for withdrawal processing with database connection"""
    
    def __init__(self):
        self.db = None
        self.paypal_client_id = os.getenv("PAYPAL_CLIENT_ID")
        self.paypal_secret = os.getenv("PAYPAL_SECRET")
        self.paypal_base_url = "https://api-m.sandbox.paypal.com"  # Use sandbox for testing
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=WithdrawalProcessorTask, name="background_jobs.withdrawal_processor.process_withdrawals")
def process_withdrawals(self):
    """Process pending withdrawal requests"""
    import asyncio
    return asyncio.run(self._process_withdrawals_async())

async def _process_withdrawals_async(self):
    """Async implementation of withdrawal processing"""
    try:
        db = await self.get_db()
        
        # Get pending withdrawals
        query = """
        SELECT w.*, u.telegram_id, u.username, u.first_name, u.last_name
        FROM withdrawals w
        JOIN users u ON w.user_id = u.id
        WHERE w.status = 'pending'
        AND w.created_at < CURRENT_TIMESTAMP - INTERVAL '5 minutes'
        ORDER BY w.created_at
        LIMIT 20
        """
        
        pending_withdrawals = await db.database.fetch_all(query)
        
        processed_count = 0
        failed_count = 0
        
        for withdrawal in pending_withdrawals:
            try:
                # Update status to processing
                await self._update_withdrawal_status(db, withdrawal['id'], 'processing')
                
                # Process based on withdrawal method
                success = False
                if withdrawal['withdrawal_method'] == 'paypal':
                    success = await self._process_paypal_withdrawal(db, withdrawal)
                elif withdrawal['withdrawal_method'] == 'bank_transfer':
                    success = await self._process_bank_transfer(db, withdrawal)
                elif withdrawal['withdrawal_method'] == 'crypto':
                    success = await self._process_crypto_withdrawal(db, withdrawal)
                
                if success:
                    await self._update_withdrawal_status(db, withdrawal['id'], 'completed')
                    processed_count += 1
                    logger.info(f"Successfully processed withdrawal {withdrawal['id']}")
                else:
                    await self._update_withdrawal_status(
                        db, withdrawal['id'], 'failed', 
                        "Processing failed - please contact support"
                    )
                    failed_count += 1
                    
            except Exception as e:
                logger.error(f"Error processing withdrawal {withdrawal['id']}: {str(e)}")
                await self._update_withdrawal_status(
                    db, withdrawal['id'], 'failed', 
                    f"Processing error: {str(e)}"
                )
                failed_count += 1
        
        logger.info(f"Withdrawal processing completed: {processed_count} processed, {failed_count} failed")
        return {"processed": processed_count, "failed": failed_count}
        
    except Exception as e:
        logger.error(f"Error in withdrawal processing: {str(e)}")
        raise

async def _process_paypal_withdrawal(self, db, withdrawal: Dict[str, Any]) -> bool:
    """Process PayPal withdrawal"""
    try:
        # Get PayPal access token
        access_token = await self._get_paypal_access_token()
        
        # Create payout
        payout_data = {
            "sender_batch_header": {
                "sender_batch_id": f"groupgrow_withdrawal_{withdrawal['id']}_{int(datetime.utcnow().timestamp())}",
                "email_subject": "GroupGrow Withdrawal",
                "email_message": "You have received a payment from GroupGrow!"
            },
            "items": [{
                "recipient_type": "EMAIL",
                "amount": {
                    "value": str(withdrawal['amount_usd']),
                    "currency": "USD"
                },
                "receiver": withdrawal['withdrawal_details']['email'],
                "note": f"GroupGrow withdrawal - {withdrawal['amount_coins']} coins",
                "sender_item_id": f"withdrawal_{withdrawal['id']}"
            }]
        }
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}"
        }
        
        response = requests.post(
            f"{self.paypal_base_url}/v1/payments/payouts",
            json=payout_data,
            headers=headers
        )
        
        if response.status_code == 201:
            payout_response = response.json()
            
            # Update withdrawal with PayPal batch ID
            update_query = """
            UPDATE withdrawals 
            SET processed_at = CURRENT_TIMESTAMP,
                withdrawal_details = withdrawal_details || $1
            WHERE id = $2
            """
            await db.database.execute(
                update_query,
                json.dumps({"paypal_batch_id": payout_response["batch_header"]["payout_batch_id"]}),
                withdrawal['id']
            )
            
            return True
        else:
            logger.error(f"PayPal payout failed for withdrawal {withdrawal['id']}: {response.text}")
            return False
            
    except Exception as e:
        logger.error(f"PayPal withdrawal processing error: {str(e)}")
        return False

async def _process_bank_transfer(self, db, withdrawal: Dict[str, Any]) -> bool:
    """Process bank transfer withdrawal (placeholder implementation)"""
    try:
        # In a real implementation, this would integrate with a bank transfer service
        # For MVP, we'll simulate the process and mark as completed
        
        # Validate bank details
        required_fields = ['account_number', 'routing_number', 'account_holder_name']
        for field in required_fields:
            if field not in withdrawal['withdrawal_details']:
                logger.error(f"Missing bank detail: {field}")
                return False
        
        # Simulate processing delay
        import asyncio
        await asyncio.sleep(2)
        
        # In production, you would:
        # 1. Validate bank account details
        # 2. Submit transfer request to banking API
        # 3. Handle response and update status accordingly
        
        logger.info(f"Bank transfer simulated for withdrawal {withdrawal['id']}")
        return True
        
    except Exception as e:
        logger.error(f"Bank transfer processing error: {str(e)}")
        return False

async def _process_crypto_withdrawal(self, db, withdrawal: Dict[str, Any]) -> bool:
    """Process cryptocurrency withdrawal (placeholder implementation)"""
    try:
        # In a real implementation, this would integrate with a crypto wallet service
        # For MVP, we'll simulate the process
        
        # Validate crypto details
        if 'wallet_address' not in withdrawal['withdrawal_details']:
            logger.error("Missing wallet address")
            return False
        
        if 'currency' not in withdrawal['withdrawal_details']:
            logger.error("Missing currency type")
            return False
        
        # Simulate processing
        import asyncio
        await asyncio.sleep(3)
        
        # In production, you would:
        # 1. Validate wallet address format
        # 2. Calculate crypto amount based on current exchange rates
        # 3. Submit transaction to blockchain
        # 4. Monitor transaction confirmation
        
        logger.info(f"Crypto withdrawal simulated for withdrawal {withdrawal['id']}")
        return True
        
    except Exception as e:
        logger.error(f"Crypto withdrawal processing error: {str(e)}")
        return False

async def _get_paypal_access_token(self) -> str:
    """Get PayPal access token"""
    auth = (self.paypal_client_id, self.paypal_secret)
    headers = {"Accept": "application/json", "Accept-Language": "en_US"}
    data = {"grant_type": "client_credentials"}
    
    response = requests.post(
        f"{self.paypal_base_url}/v1/oauth2/token",
        headers=headers,
        data=data,
        auth=auth
    )
    
    if response.status_code != 200:
        raise Exception("Failed to get PayPal access token")
    
    return response.json()["access_token"]

async def _update_withdrawal_status(self, db, withdrawal_id: int, status: str, 
                                  failure_reason: str = None):
    """Update withdrawal status"""
    if failure_reason:
        query = """
        UPDATE withdrawals 
        SET status = $1, failure_reason = $2, updated_at = CURRENT_TIMESTAMP
        WHERE id = $3
        """
        await db.database.execute(query, status, failure_reason, withdrawal_id)
    else:
        query = """
        UPDATE withdrawals 
        SET status = $1, processed_at = CURRENT_TIMESTAMP, updated_at = CURRENT_TIMESTAMP
        WHERE id = $2
        """
        await db.database.execute(query, status, withdrawal_id)

@celery_app.task(bind=True, base=WithdrawalProcessorTask, name="background_jobs.withdrawal_processor.process_single_withdrawal")
def process_single_withdrawal(self, withdrawal_id: int):
    """Process a single withdrawal request"""
    import asyncio
    return asyncio.run(self._process_single_withdrawal_async(withdrawal_id))

async def _process_single_withdrawal_async(self, withdrawal_id: int):
    """Async implementation of single withdrawal processing"""
    try:
        db = await self.get_db()
        
        # Get withdrawal details
        query = """
        SELECT w.*, u.telegram_id, u.username, u.first_name, u.last_name
        FROM withdrawals w
        JOIN users u ON w.user_id = u.id
        WHERE w.id = $1 AND w.status = 'pending'
        """
        
        withdrawal = await db.database.fetch_one(query, withdrawal_id)
        
        if not withdrawal:
            logger.warning(f"Withdrawal {withdrawal_id} not found or not pending")
            return {"status": "not_found", "message": "Withdrawal not found or not pending"}
        
        # Update status to processing
        await self._update_withdrawal_status(db, withdrawal_id, 'processing')
        
        # Process based on withdrawal method
        success = False
        if withdrawal['withdrawal_method'] == 'paypal':
            success = await self._process_paypal_withdrawal(db, withdrawal)
        elif withdrawal['withdrawal_method'] == 'bank_transfer':
            success = await self._process_bank_transfer(db, withdrawal)
        elif withdrawal['withdrawal_method'] == 'crypto':
            success = await self._process_crypto_withdrawal(db, withdrawal)
        
        if success:
            await self._update_withdrawal_status(db, withdrawal_id, 'completed')
            logger.info(f"Successfully processed withdrawal {withdrawal_id}")
            return {"status": "completed", "withdrawal_id": withdrawal_id}
        else:
            await self._update_withdrawal_status(
                db, withdrawal_id, 'failed', 
                "Processing failed - please contact support"
            )
            return {"status": "failed", "withdrawal_id": withdrawal_id}
            
    except Exception as e:
        logger.error(f"Error processing single withdrawal {withdrawal_id}: {str(e)}")
        await self._update_withdrawal_status(
            db, withdrawal_id, 'failed', 
            f"Processing error: {str(e)}"
        )
        raise

@celery_app.task(bind=True, base=WithdrawalProcessorTask, name="background_jobs.withdrawal_processor.refund_failed_withdrawals")
def refund_failed_withdrawals(self):
    """Refund coins for failed withdrawals"""
    import asyncio
    return asyncio.run(self._refund_failed_withdrawals_async())

async def _refund_failed_withdrawals_async(self):
    """Async implementation of failed withdrawal refunds"""
    try:
        db = await self.get_db()
        
        # Get failed withdrawals that haven't been refunded
        query = """
        SELECT w.*, COUNT(t.id) as refund_count
        FROM withdrawals w
        LEFT JOIN transactions t ON w.id = t.reference_id 
            AND t.reference_type = 'withdrawal' 
            AND t.transaction_type = 'refund'
        WHERE w.status = 'failed'
        AND w.updated_at < CURRENT_TIMESTAMP - INTERVAL '1 hour'
        GROUP BY w.id
        HAVING COUNT(t.id) = 0
        """
        
        failed_withdrawals = await db.database.fetch_all(query)
        
        refunded_count = 0
        
        for withdrawal in failed_withdrawals:
            try:
                # Create refund transaction
                transaction_id = await db.create_transaction(
                    user_id=withdrawal['user_id'],
                    transaction_type='refund',
                    amount=withdrawal['amount_coins'],
                    reference_id=withdrawal['id'],
                    reference_type='withdrawal',
                    description=f"Refund for failed withdrawal: {withdrawal['amount_coins']} coins"
                )
                
                refunded_count += 1
                logger.info(f"Refunded {withdrawal['amount_coins']} coins for failed withdrawal {withdrawal['id']}")
                
            except Exception as e:
                logger.error(f"Error refunding withdrawal {withdrawal['id']}: {str(e)}")
        
        logger.info(f"Refunded {refunded_count} failed withdrawals")
        return {"refunded_count": refunded_count}
        
    except Exception as e:
        logger.error(f"Error refunding failed withdrawals: {str(e)}")
        raise

