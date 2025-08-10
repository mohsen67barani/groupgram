"""
Withdrawal processing endpoints for GroupGrow MVP
"""
from typing import Optional
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Depends, status, Query
from database import get_database
from auth import get_current_user, get_current_earner
from models import *

router = APIRouter(prefix="/withdrawals", tags=["withdrawals"])

# Withdrawal configuration
COIN_TO_USD_RATE = 0.01  # 1 coin = $0.01 USD
MIN_WITHDRAWAL_COINS = 1000  # Minimum 1000 coins ($10)
WITHDRAWAL_FEE_PERCENTAGE = 0.05  # 5% fee

@router.get("/rates", response_model=ApiResponse)
async def get_withdrawal_rates():
    """Get current withdrawal rates and fees"""
    return ApiResponse(
        success=True,
        message="Withdrawal rates retrieved",
        data={
            "coin_to_usd_rate": COIN_TO_USD_RATE,
            "minimum_withdrawal_coins": MIN_WITHDRAWAL_COINS,
            "withdrawal_fee_percentage": WITHDRAWAL_FEE_PERCENTAGE,
            "minimum_withdrawal_usd": MIN_WITHDRAWAL_COINS * COIN_TO_USD_RATE
        }
    )

@router.post("/", response_model=ApiResponse)
async def create_withdrawal_request(
    withdrawal_data: WithdrawalCreate,
    current_user: User = Depends(get_current_earner)
):
    """Create a new withdrawal request"""
    db = get_database()
    
    # Validate minimum withdrawal amount
    if withdrawal_data.amount_coins < MIN_WITHDRAWAL_COINS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Minimum withdrawal is {MIN_WITHDRAWAL_COINS} coins"
        )
    
    # Check user's coin balance
    user_balance = await db.get_user_coin_balance(current_user.id)
    if user_balance < withdrawal_data.amount_coins:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient coin balance"
        )
    
    # Calculate USD amount after fees
    gross_usd = withdrawal_data.amount_coins * COIN_TO_USD_RATE
    fee_amount = gross_usd * WITHDRAWAL_FEE_PERCENTAGE
    net_usd = gross_usd - fee_amount
    
    # Validate withdrawal details based on method
    if not _validate_withdrawal_details(withdrawal_data.withdrawal_method, withdrawal_data.withdrawal_details):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid withdrawal details for the selected method"
        )
    
    # Create withdrawal request
    query = """
    INSERT INTO withdrawals (
        user_id, amount_coins, amount_usd, withdrawal_method, withdrawal_details
    )
    VALUES ($1, $2, $3, $4, $5)
    RETURNING *
    """
    withdrawal = await db.database.fetch_one(
        query,
        current_user.id,
        withdrawal_data.amount_coins,
        net_usd,
        withdrawal_data.withdrawal_method,
        withdrawal_data.withdrawal_details
    )
    
    # Create pending transaction to hold the coins
    await db.create_transaction(
        user_id=current_user.id,
        transaction_type="withdrawal",
        amount=-withdrawal_data.amount_coins,
        reference_id=withdrawal["id"],
        reference_type="withdrawal",
        description=f"Withdrawal request: {withdrawal_data.amount_coins} coins to {withdrawal_data.withdrawal_method}"
    )
    
    return ApiResponse(
        success=True,
        message="Withdrawal request created successfully",
        data={
            **dict(withdrawal),
            "fee_amount_usd": fee_amount,
            "gross_amount_usd": gross_usd
        }
    )

@router.get("/", response_model=ApiResponse)
async def get_user_withdrawals(
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=100),
    status: Optional[WithdrawalStatus] = None,
    current_user: User = Depends(get_current_user)
):
    """Get user's withdrawal history"""
    db = get_database()
    
    # Build query with filters
    where_conditions = ["user_id = $1"]
    params = [current_user.id]
    param_count = 2
    
    if status:
        where_conditions.append(f"status = ${param_count}")
        params.append(status.value)
        param_count += 1
    
    where_clause = " AND ".join(where_conditions)
    offset = (page - 1) * per_page
    
    # Get withdrawals
    query = f"""
    SELECT * FROM withdrawals 
    WHERE {where_clause}
    ORDER BY created_at DESC
    LIMIT ${param_count} OFFSET ${param_count + 1}
    """
    params.extend([per_page, offset])
    withdrawals = await db.database.fetch_all(query, *params)
    
    # Get total count
    count_query = f"SELECT COUNT(*) FROM withdrawals WHERE {where_clause}"
    total = await db.database.fetch_val(count_query, *params[:-2])
    
    return PaginatedResponse(
        success=True,
        data=[Withdrawal(**dict(w)) for w in withdrawals],
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )

@router.get("/{withdrawal_id}", response_model=ApiResponse)
async def get_withdrawal_details(
    withdrawal_id: int,
    current_user: User = Depends(get_current_user)
):
    """Get specific withdrawal details"""
    db = get_database()
    
    query = "SELECT * FROM withdrawals WHERE id = $1 AND user_id = $2"
    withdrawal = await db.database.fetch_one(query, withdrawal_id, current_user.id)
    
    if not withdrawal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Withdrawal not found"
        )
    
    return ApiResponse(
        success=True,
        message="Withdrawal details retrieved",
        data=Withdrawal(**dict(withdrawal))
    )

@router.patch("/{withdrawal_id}/cancel", response_model=ApiResponse)
async def cancel_withdrawal(
    withdrawal_id: int,
    current_user: User = Depends(get_current_user)
):
    """Cancel a pending withdrawal request"""
    db = get_database()
    
    # Check if withdrawal exists and is pending
    query = "SELECT * FROM withdrawals WHERE id = $1 AND user_id = $2"
    withdrawal = await db.database.fetch_one(query, withdrawal_id, current_user.id)
    
    if not withdrawal:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Withdrawal not found"
        )
    
    if withdrawal["status"] != "pending":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only pending withdrawals can be cancelled"
        )
    
    # Update withdrawal status
    update_query = """
    UPDATE withdrawals 
    SET status = 'cancelled', updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    RETURNING *
    """
    updated_withdrawal = await db.database.fetch_one(update_query, withdrawal_id)
    
    # Refund the coins by creating a refund transaction
    await db.create_transaction(
        user_id=current_user.id,
        transaction_type="refund",
        amount=withdrawal["amount_coins"],
        reference_id=withdrawal_id,
        reference_type="withdrawal",
        description=f"Withdrawal cancellation refund: {withdrawal['amount_coins']} coins"
    )
    
    return ApiResponse(
        success=True,
        message="Withdrawal cancelled successfully",
        data=Withdrawal(**dict(updated_withdrawal))
    )

def _validate_withdrawal_details(method: str, details: dict) -> bool:
    """Validate withdrawal details based on method"""
    if method == "paypal":
        return "email" in details and "@" in details["email"]
    elif method == "bank_transfer":
        required_fields = ["account_number", "routing_number", "account_holder_name"]
        return all(field in details for field in required_fields)
    elif method == "crypto":
        return "wallet_address" in details and "currency" in details
    else:
        return False

