"""
Celery application for GroupGrow MVP background jobs
"""
import os
from celery import Celery
from dotenv import load_dotenv

load_dotenv()

# Create Celery app
celery_app = Celery(
    "groupgrow_jobs",
    broker=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    backend=os.getenv("REDIS_URL", "redis://localhost:6379/0"),
    include=[
        "background_jobs.payment_processor",
        "background_jobs.membership_verifier", 
        "background_jobs.payout_releaser",
        "background_jobs.refund_processor",
        "background_jobs.fraud_detector",
        "background_jobs.withdrawal_processor"
    ]
)

# Celery configuration
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=30 * 60,  # 30 minutes
    task_soft_time_limit=25 * 60,  # 25 minutes
    worker_prefetch_multiplier=1,
    worker_max_tasks_per_child=1000,
)

# Periodic tasks configuration
celery_app.conf.beat_schedule = {
    "process-membership-verification": {
        "task": "background_jobs.membership_verifier.verify_memberships",
        "schedule": 300.0,  # Every 5 minutes
    },
    "release-eligible-payouts": {
        "task": "background_jobs.payout_releaser.release_payouts",
        "schedule": 600.0,  # Every 10 minutes
    },
    "detect-fraud-patterns": {
        "task": "background_jobs.fraud_detector.detect_fraud",
        "schedule": 1800.0,  # Every 30 minutes
    },
    "process-pending-withdrawals": {
        "task": "background_jobs.withdrawal_processor.process_withdrawals",
        "schedule": 3600.0,  # Every hour
    },
    "cleanup-expired-tasks": {
        "task": "background_jobs.membership_verifier.cleanup_expired_tasks",
        "schedule": 7200.0,  # Every 2 hours
    },
}

if __name__ == "__main__":
    celery_app.start()

