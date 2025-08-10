"""
Admin endpoints for GroupGrow MVP
"""
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Depends, status, Query
from database import get_database
from auth import get_current_user
from models import *

router = APIRouter(prefix="/admin", tags=["admin"])

async def get_admin_user(current_user: User = Depends(get_current_user)) -> User:
    """Ensure current user is an admin (for now, check if user_type is advertiser and has admin flag)"""
    # For MVP, we'll use a simple check - in production, add proper admin roles
    if current_user.user_type != "advertiser":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required"
        )
    return current_user

@router.get("/users", response_model=ApiResponse)
async def get_all_users(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    user_type: Optional[UserType] = None,
    is_banned: Optional[bool] = None,
    admin_user: User = Depends(get_admin_user)
):
    """Get all users with pagination and filters"""
    db = get_database()
    
    # Build query with filters
    where_conditions = ["1=1"]
    params = []
    param_count = 1
    
    if user_type:
        where_conditions.append(f"user_type = ${param_count}")
        params.append(user_type.value)
        param_count += 1
    
    if is_banned is not None:
        where_conditions.append(f"is_banned = ${param_count}")
        params.append(is_banned)
        param_count += 1
    
    where_clause = " AND ".join(where_conditions)
    offset = (page - 1) * per_page
    
    # Get users
    query = f"""
    SELECT * FROM users 
    WHERE {where_clause}
    ORDER BY created_at DESC
    LIMIT ${param_count} OFFSET ${param_count + 1}
    """
    params.extend([per_page, offset])
    users = await db.database.fetch_all(query, *params)
    
    # Get total count
    count_query = f"SELECT COUNT(*) FROM users WHERE {where_clause}"
    total = await db.database.fetch_val(count_query, *params[:-2])
    
    return PaginatedResponse(
        success=True,
        data=[User(**dict(u)) for u in users],
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )

@router.patch("/users/{user_id}/ban", response_model=ApiResponse)
async def ban_user(
    user_id: int,
    ban: bool = True,
    reason: Optional[str] = None,
    admin_user: User = Depends(get_admin_user)
):
    """Ban or unban a user"""
    db = get_database()
    
    # Update user ban status
    query = """
    UPDATE users 
    SET is_banned = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    RETURNING *
    """
    updated_user = await db.database.fetch_one(query, ban, user_id)
    
    if not updated_user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Log admin action
    log_query = """
    INSERT INTO admin_actions (admin_user_id, target_user_id, action_type, description, data)
    VALUES ($1, $2, $3, $4, $5)
    """
    action_type = "ban_user" if ban else "unban_user"
    description = f"User {'banned' if ban else 'unbanned'}: {reason or 'No reason provided'}"
    await db.database.execute(
        log_query, admin_user.id, user_id, action_type, description, {"reason": reason}
    )
    
    return ApiResponse(
        success=True,
        message=f"User {'banned' if ban else 'unbanned'} successfully",
        data=User(**dict(updated_user))
    )

@router.get("/campaigns", response_model=ApiResponse)
async def get_all_campaigns(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[CampaignStatus] = None,
    admin_user: User = Depends(get_admin_user)
):
    """Get all campaigns with pagination and filters"""
    db = get_database()
    
    # Build query with filters
    where_conditions = ["1=1"]
    params = []
    param_count = 1
    
    if status:
        where_conditions.append(f"status = ${param_count}")
        params.append(status.value)
        param_count += 1
    
    where_clause = " AND ".join(where_conditions)
    offset = (page - 1) * per_page
    
    # Get campaigns with advertiser info
    query = f"""
    SELECT c.*, u.username as advertiser_username, u.first_name as advertiser_first_name
    FROM campaigns c
    JOIN users u ON c.advertiser_id = u.id
    WHERE {where_clause}
    ORDER BY c.created_at DESC
    LIMIT ${param_count} OFFSET ${param_count + 1}
    """
    params.extend([per_page, offset])
    campaigns = await db.database.fetch_all(query, *params)
    
    # Get total count
    count_query = f"SELECT COUNT(*) FROM campaigns WHERE {where_clause}"
    total = await db.database.fetch_val(count_query, *params[:-2])
    
    return PaginatedResponse(
        success=True,
        data=[dict(c) for c in campaigns],
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )

@router.patch("/campaigns/{campaign_id}/status", response_model=ApiResponse)
async def update_campaign_status(
    campaign_id: int,
    new_status: CampaignStatus,
    reason: Optional[str] = None,
    admin_user: User = Depends(get_admin_user)
):
    """Update campaign status (admin override)"""
    db = get_database()
    
    # Update campaign status
    query = """
    UPDATE campaigns 
    SET status = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    RETURNING *
    """
    updated_campaign = await db.database.fetch_one(query, new_status.value, campaign_id)
    
    if not updated_campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found"
        )
    
    # Log admin action
    log_query = """
    INSERT INTO admin_actions (admin_user_id, target_user_id, action_type, description, data)
    VALUES ($1, $2, $3, $4, $5)
    """
    description = f"Campaign status changed to {new_status.value}: {reason or 'No reason provided'}"
    await db.database.execute(
        log_query, admin_user.id, updated_campaign["advertiser_id"], 
        "update_campaign_status", description, 
        {"campaign_id": campaign_id, "new_status": new_status.value, "reason": reason}
    )
    
    return ApiResponse(
        success=True,
        message="Campaign status updated successfully",
        data=Campaign(**dict(updated_campaign))
    )

@router.get("/fraud-logs", response_model=ApiResponse)
async def get_fraud_logs(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    severity: Optional[str] = Query(None, regex="^(low|medium|high)$"),
    admin_user: User = Depends(get_admin_user)
):
    """Get fraud detection logs"""
    db = get_database()
    
    # Build query with filters
    where_conditions = ["1=1"]
    params = []
    param_count = 1
    
    if severity:
        where_conditions.append(f"severity = ${param_count}")
        params.append(severity)
        param_count += 1
    
    where_clause = " AND ".join(where_conditions)
    offset = (page - 1) * per_page
    
    # Get fraud logs with user info
    query = f"""
    SELECT fl.*, u.username, u.first_name, u.last_name
    FROM fraud_logs fl
    JOIN users u ON fl.user_id = u.id
    WHERE {where_clause}
    ORDER BY fl.created_at DESC
    LIMIT ${param_count} OFFSET ${param_count + 1}
    """
    params.extend([per_page, offset])
    logs = await db.database.fetch_all(query, *params)
    
    # Get total count
    count_query = f"SELECT COUNT(*) FROM fraud_logs WHERE {where_clause}"
    total = await db.database.fetch_val(count_query, *params[:-2])
    
    return PaginatedResponse(
        success=True,
        data=[dict(log) for log in logs],
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )

@router.post("/users/{user_id}/adjust-balance", response_model=ApiResponse)
async def adjust_user_balance(
    user_id: int,
    amount: int,
    reason: str,
    admin_user: User = Depends(get_admin_user)
):
    """Manually adjust user's coin balance"""
    db = get_database()
    
    # Check if user exists
    user_query = "SELECT * FROM users WHERE id = $1"
    user = await db.database.fetch_one(user_query, user_id)
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    # Create adjustment transaction
    transaction_id = await db.create_transaction(
        user_id=user_id,
        transaction_type="admin_adjustment",
        amount=amount,
        description=f"Admin balance adjustment: {reason}"
    )
    
    # Log admin action
    log_query = """
    INSERT INTO admin_actions (admin_user_id, target_user_id, action_type, description, data)
    VALUES ($1, $2, $3, $4, $5)
    """
    description = f"Balance adjusted by {amount} coins: {reason}"
    await db.database.execute(
        log_query, admin_user.id, user_id, "adjust_balance", description,
        {"amount": amount, "reason": reason, "transaction_id": transaction_id}
    )
    
    # Get new balance
    new_balance = await db.get_user_coin_balance(user_id)
    
    return ApiResponse(
        success=True,
        message="Balance adjusted successfully",
        data={"new_balance": new_balance, "adjustment": amount}
    )

@router.get("/stats", response_model=ApiResponse)
async def get_admin_stats(admin_user: User = Depends(get_admin_user)):
    """Get platform statistics"""
    db = get_database()
    
    # Get various stats
    stats_queries = {
        "total_users": "SELECT COUNT(*) FROM users",
        "total_advertisers": "SELECT COUNT(*) FROM users WHERE user_type = 'advertiser'",
        "total_earners": "SELECT COUNT(*) FROM users WHERE user_type = 'earner'",
        "banned_users": "SELECT COUNT(*) FROM users WHERE is_banned = true",
        "active_campaigns": "SELECT COUNT(*) FROM campaigns WHERE status = 'active'",
        "total_campaigns": "SELECT COUNT(*) FROM campaigns",
        "total_transactions": "SELECT COUNT(*) FROM transactions",
        "total_coins_in_circulation": "SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE status = 'completed'",
        "pending_withdrawals": "SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'",
        "fraud_incidents": "SELECT COUNT(*) FROM fraud_logs WHERE severity IN ('medium', 'high')"
    }
    
    stats = {}
    for key, query in stats_queries.items():
        stats[key] = await db.database.fetch_val(query)
    
    return ApiResponse(
        success=True,
        message="Admin statistics retrieved",
        data=stats
    )

