"""
Fraud detector for GroupGrow MVP
Detects and handles fraudulent activities
"""
import logging
from datetime import datetime, timedelta
from typing import List, Dict, Any
from celery import Task
from celery_app import celery_app
from database import get_database

logger = logging.getLogger(__name__)

class FraudDetectorTask(Task):
    """Base task class for fraud detection with database connection"""
    
    def __init__(self):
        self.db = None
    
    async def get_db(self):
        if not self.db:
            self.db = get_database()
            await self.db.connect()
        return self.db

@celery_app.task(bind=True, base=FraudDetectorTask, name="background_jobs.fraud_detector.detect_fraud")
def detect_fraud(self):
    """Main fraud detection task"""
    import asyncio
    return asyncio.run(self._detect_fraud_async())

async def _detect_fraud_async(self):
    """Async implementation of fraud detection"""
    try:
        db = await self.get_db()
        
        # Run all fraud detection checks
        results = await asyncio.gather(
            self._detect_rapid_join_leave(db),
            self._detect_mass_campaign_joining(db),
            self._detect_suspicious_withdrawal_patterns(db),
            self._detect_duplicate_accounts(db),
            self._detect_campaign_manipulation(db),
            return_exceptions=True
        )
        
        total_incidents = sum(r.get('incidents', 0) for r in results if isinstance(r, dict))
        
        logger.info(f"Fraud detection completed: {total_incidents} total incidents detected")
        return {"total_incidents": total_incidents, "results": results}
        
    except Exception as e:
        logger.error(f"Error in fraud detection: {str(e)}")
        raise

async def _detect_rapid_join_leave(self, db) -> Dict[str, Any]:
    """Detect users with rapid join/leave patterns"""
    try:
        # Find users with multiple quick joins/leaves in the last 24 hours
        query = """
        SELECT earner_id, COUNT(*) as rapid_leaves,
               ARRAY_AGG(campaign_id) as campaign_ids
        FROM join_tasks 
        WHERE status = 'left' 
        AND joined_at IS NOT NULL 
        AND left_at IS NOT NULL
        AND (left_at::timestamp - joined_at::timestamp) < INTERVAL '1 hour'
        AND created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours'
        GROUP BY earner_id
        HAVING COUNT(*) >= 3
        """
        
        rapid_leavers = await db.database.fetch_all(query)
        
        incidents = 0
        for user_data in rapid_leavers:
            await self._log_fraud_incident(
                db,
                user_data['earner_id'],
                'rapid_join_leave',
                f"User performed {user_data['rapid_leaves']} rapid join/leave actions in 24 hours",
                'high',
                {
                    'rapid_leaves_count': user_data['rapid_leaves'],
                    'campaign_ids': user_data['campaign_ids']
                }
            )
            
            # Consider banning user if they have too many rapid leaves
            if user_data['rapid_leaves'] >= 5:
                await self._flag_user_for_review(db, user_data['earner_id'], 'rapid_join_leave_ban')
            
            incidents += 1
            logger.warning(f"Rapid join/leave detected: User {user_data['earner_id']} - {user_data['rapid_leaves']} incidents")
        
        return {"type": "rapid_join_leave", "incidents": incidents}
        
    except Exception as e:
        logger.error(f"Error detecting rapid join/leave: {str(e)}")
        return {"type": "rapid_join_leave", "incidents": 0, "error": str(e)}

async def _detect_mass_campaign_joining(self, db) -> Dict[str, Any]:
    """Detect users joining too many campaigns simultaneously"""
    try:
        # Find users joining many campaigns in a short time
        query = """
        SELECT earner_id, COUNT(DISTINCT campaign_id) as campaign_count,
               ARRAY_AGG(DISTINCT campaign_id) as campaign_ids
        FROM join_tasks 
        WHERE status IN ('pending', 'joined')
        AND created_at > CURRENT_TIMESTAMP - INTERVAL '1 hour'
        GROUP BY earner_id
        HAVING COUNT(DISTINCT campaign_id) >= 10
        """
        
        mass_joiners = await db.database.fetch_all(query)
        
        incidents = 0
        for user_data in mass_joiners:
            await self._log_fraud_incident(
                db,
                user_data['earner_id'],
                'mass_campaign_joining',
                f"User joined {user_data['campaign_count']} campaigns in 1 hour",
                'medium',
                {
                    'campaigns_joined': user_data['campaign_count'],
                    'campaign_ids': user_data['campaign_ids']
                }
            )
            
            incidents += 1
            logger.warning(f"Mass joining detected: User {user_data['earner_id']} - {user_data['campaign_count']} campaigns")
        
        return {"type": "mass_campaign_joining", "incidents": incidents}
        
    except Exception as e:
        logger.error(f"Error detecting mass campaign joining: {str(e)}")
        return {"type": "mass_campaign_joining", "incidents": 0, "error": str(e)}

async def _detect_suspicious_withdrawal_patterns(self, db) -> Dict[str, Any]:
    """Detect suspicious withdrawal patterns"""
    try:
        # Find users with rapid withdrawals after joining campaigns
        query = """
        SELECT u.id as user_id, u.telegram_id,
               COUNT(w.id) as withdrawal_count,
               SUM(w.amount_coins) as total_withdrawn,
               MIN(jt.created_at) as first_join,
               MAX(w.created_at) as last_withdrawal
        FROM users u
        JOIN withdrawals w ON u.id = w.user_id
        JOIN join_tasks jt ON u.id = jt.earner_id
        WHERE w.created_at > CURRENT_TIMESTAMP - INTERVAL '7 days'
        AND w.status IN ('pending', 'completed')
        GROUP BY u.id, u.telegram_id
        HAVING COUNT(w.id) >= 3
        AND (MAX(w.created_at) - MIN(jt.created_at)) < INTERVAL '24 hours'
        """
        
        suspicious_withdrawers = await db.database.fetch_all(query)
        
        incidents = 0
        for user_data in suspicious_withdrawers:
            await self._log_fraud_incident(
                db,
                user_data['user_id'],
                'suspicious_withdrawal_pattern',
                f"User made {user_data['withdrawal_count']} withdrawals totaling {user_data['total_withdrawn']} coins within 24 hours of joining",
                'high',
                {
                    'withdrawal_count': user_data['withdrawal_count'],
                    'total_withdrawn': user_data['total_withdrawn'],
                    'time_between_join_withdraw': str(user_data['last_withdrawal'] - user_data['first_join'])
                }
            )
            
            incidents += 1
            logger.warning(f"Suspicious withdrawal pattern: User {user_data['user_id']} - {user_data['withdrawal_count']} withdrawals")
        
        return {"type": "suspicious_withdrawal_pattern", "incidents": incidents}
        
    except Exception as e:
        logger.error(f"Error detecting suspicious withdrawal patterns: {str(e)}")
        return {"type": "suspicious_withdrawal_pattern", "incidents": 0, "error": str(e)}

async def _detect_duplicate_accounts(self, db) -> Dict[str, Any]:
    """Detect potential duplicate accounts"""
    try:
        # Find users with similar names or patterns that might indicate duplicates
        # This is a basic implementation - in production, you'd use more sophisticated methods
        query = """
        SELECT first_name, last_name, COUNT(*) as account_count,
               ARRAY_AGG(id) as user_ids,
               ARRAY_AGG(telegram_id) as telegram_ids
        FROM users 
        WHERE first_name IS NOT NULL 
        AND last_name IS NOT NULL
        AND created_at > CURRENT_TIMESTAMP - INTERVAL '7 days'
        GROUP BY first_name, last_name
        HAVING COUNT(*) >= 3
        """
        
        potential_duplicates = await db.database.fetch_all(query)
        
        incidents = 0
        for duplicate_group in potential_duplicates:
            # Log for each user in the group
            for user_id in duplicate_group['user_ids']:
                await self._log_fraud_incident(
                    db,
                    user_id,
                    'potential_duplicate_account',
                    f"User has same name as {duplicate_group['account_count']} other accounts created recently",
                    'low',
                    {
                        'duplicate_count': duplicate_group['account_count'],
                        'duplicate_user_ids': duplicate_group['user_ids'],
                        'name': f"{duplicate_group['first_name']} {duplicate_group['last_name']}"
                    }
                )
            
            incidents += 1
            logger.info(f"Potential duplicates detected: {duplicate_group['account_count']} accounts with name '{duplicate_group['first_name']} {duplicate_group['last_name']}'")
        
        return {"type": "potential_duplicate_account", "incidents": incidents}
        
    except Exception as e:
        logger.error(f"Error detecting duplicate accounts: {str(e)}")
        return {"type": "potential_duplicate_account", "incidents": 0, "error": str(e)}

async def _detect_campaign_manipulation(self, db) -> Dict[str, Any]:
    """Detect potential campaign manipulation"""
    try:
        # Find campaigns with unusual patterns
        query = """
        SELECT c.id as campaign_id, c.advertiser_id, c.title,
               COUNT(jt.id) as total_joins,
               COUNT(CASE WHEN jt.status = 'left' THEN 1 END) as early_leaves,
               COUNT(CASE WHEN jt.status = 'verified' THEN 1 END) as completed_stays
        FROM campaigns c
        LEFT JOIN join_tasks jt ON c.id = jt.campaign_id
        WHERE c.created_at > CURRENT_TIMESTAMP - INTERVAL '7 days'
        GROUP BY c.id, c.advertiser_id, c.title
        HAVING COUNT(jt.id) > 0
        AND (COUNT(CASE WHEN jt.status = 'left' THEN 1 END)::float / COUNT(jt.id)) > 0.8
        """
        
        suspicious_campaigns = await db.database.fetch_all(query)
        
        incidents = 0
        for campaign in suspicious_campaigns:
            await self._log_fraud_incident(
                db,
                campaign['advertiser_id'],
                'campaign_manipulation',
                f"Campaign '{campaign['title']}' has unusually high early leave rate: {campaign['early_leaves']}/{campaign['total_joins']}",
                'medium',
                {
                    'campaign_id': campaign['campaign_id'],
                    'total_joins': campaign['total_joins'],
                    'early_leaves': campaign['early_leaves'],
                    'early_leave_rate': campaign['early_leaves'] / campaign['total_joins']
                }
            )
            
            incidents += 1
            logger.warning(f"Campaign manipulation detected: Campaign {campaign['campaign_id']} - {campaign['early_leaves']}/{campaign['total_joins']} early leaves")
        
        return {"type": "campaign_manipulation", "incidents": incidents}
        
    except Exception as e:
        logger.error(f"Error detecting campaign manipulation: {str(e)}")
        return {"type": "campaign_manipulation", "incidents": 0, "error": str(e)}

async def _log_fraud_incident(self, db, user_id: int, fraud_type: str, 
                            description: str, severity: str = "medium",
                            data: Dict[str, Any] = None):
    """Log a fraud incident"""
    query = """
    INSERT INTO fraud_logs (user_id, fraud_type, description, severity, data)
    VALUES ($1, $2, $3, $4, $5)
    """
    await db.database.execute(query, user_id, fraud_type, description, severity, data or {})

async def _flag_user_for_review(self, db, user_id: int, reason: str):
    """Flag user for manual review"""
    # In a production system, this might send notifications to admins
    # For now, we'll just log it as a high-severity fraud incident
    await self._log_fraud_incident(
        db,
        user_id,
        'flagged_for_review',
        f"User flagged for manual review: {reason}",
        'high',
        {'reason': reason, 'flagged_at': datetime.utcnow().isoformat()}
    )
    
    logger.critical(f"User {user_id} flagged for manual review: {reason}")

@celery_app.task(bind=True, base=FraudDetectorTask, name="background_jobs.fraud_detector.review_fraud_incidents")
def review_fraud_incidents(self):
    """Review and take action on fraud incidents"""
    import asyncio
    return asyncio.run(self._review_fraud_incidents_async())

async def _review_fraud_incidents_async(self):
    """Async implementation of fraud incident review"""
    try:
        db = await self.get_db()
        
        # Get high-severity fraud incidents from the last 24 hours
        query = """
        SELECT fl.*, u.telegram_id, u.username
        FROM fraud_logs fl
        JOIN users u ON fl.user_id = u.id
        WHERE fl.severity = 'high'
        AND fl.created_at > CURRENT_TIMESTAMP - INTERVAL '24 hours'
        AND fl.action_taken IS NULL
        ORDER BY fl.created_at DESC
        """
        
        high_severity_incidents = await db.database.fetch_all(query)
        
        actions_taken = 0
        
        for incident in high_severity_incidents:
            try:
                action = await self._determine_fraud_action(db, incident)
                
                if action:
                    await self._execute_fraud_action(db, incident['id'], incident['user_id'], action)
                    actions_taken += 1
                    
            except Exception as e:
                logger.error(f"Error reviewing fraud incident {incident['id']}: {str(e)}")
        
        logger.info(f"Reviewed {len(high_severity_incidents)} high-severity incidents, took {actions_taken} actions")
        return {"reviewed": len(high_severity_incidents), "actions_taken": actions_taken}
        
    except Exception as e:
        logger.error(f"Error reviewing fraud incidents: {str(e)}")
        raise

async def _determine_fraud_action(self, db, incident: Dict[str, Any]) -> str:
    """Determine what action to take for a fraud incident"""
    fraud_type = incident['fraud_type']
    user_id = incident['user_id']
    
    # Count previous incidents for this user
    count_query = """
    SELECT COUNT(*) as incident_count
    FROM fraud_logs 
    WHERE user_id = $1 
    AND severity IN ('medium', 'high')
    AND created_at > CURRENT_TIMESTAMP - INTERVAL '30 days'
    """
    
    incident_count = await db.database.fetch_val(count_query, user_id)
    
    # Determine action based on fraud type and history
    if fraud_type == 'rapid_join_leave' and incident_count >= 3:
        return 'temporary_ban'
    elif fraud_type == 'suspicious_withdrawal_pattern':
        return 'freeze_withdrawals'
    elif incident_count >= 5:
        return 'permanent_ban'
    elif incident_count >= 3:
        return 'warning'
    
    return None

async def _execute_fraud_action(self, db, incident_id: int, user_id: int, action: str):
    """Execute fraud prevention action"""
    try:
        if action == 'temporary_ban':
            # Ban user for 7 days
            ban_query = """
            UPDATE users 
            SET is_banned = true, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """
            await db.database.execute(ban_query, user_id)
            
        elif action == 'permanent_ban':
            # Permanently ban user
            ban_query = """
            UPDATE users 
            SET is_banned = true, is_active = false, updated_at = CURRENT_TIMESTAMP
            WHERE id = $1
            """
            await db.database.execute(ban_query, user_id)
            
        elif action == 'freeze_withdrawals':
            # Cancel pending withdrawals
            freeze_query = """
            UPDATE withdrawals 
            SET status = 'cancelled', 
                failure_reason = 'Account frozen due to suspicious activity',
                updated_at = CURRENT_TIMESTAMP
            WHERE user_id = $1 AND status = 'pending'
            """
            await db.database.execute(freeze_query, user_id)
        
        # Update fraud log with action taken
        update_query = """
        UPDATE fraud_logs 
        SET action_taken = $1
        WHERE id = $2
        """
        await db.database.execute(update_query, action, incident_id)
        
        logger.info(f"Executed fraud action '{action}' for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error executing fraud action '{action}' for user {user_id}: {str(e)}")
        raise

