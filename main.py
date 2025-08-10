"""
GroupGrow MVP - FastAPI Backend Application
"""
import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Depends, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from database import init_database, close_database, get_database
from auth import authenticate_telegram_user, get_current_user, get_current_advertiser, get_current_earner
from models import *
from admin import router as admin_router
from withdrawals import router as withdrawals_router
from payments import router as payments_router

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager"""
    # Startup
    await init_database()
    logger.info("GroupGrow MVP backend started")
    yield
    # Shutdown
    await close_database()
    logger.info("GroupGrow MVP backend stopped")

# Create FastAPI app
app = FastAPI(
    title="GroupGrow MVP API",
    description="Backend API for GroupGrow Telegram Mini-App",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(admin_router)
app.include_router(withdrawals_router)
app.include_router(payments_router)

# Health check endpoint
@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "groupgrow-mvp"}

# Authentication endpoints
@app.post("/auth/telegram", response_model=ApiResponse)
async def telegram_login(auth_data: TelegramAuthData):
    """Authenticate user with Telegram Login Widget"""
    try:
        result = await authenticate_telegram_user(auth_data)
        return ApiResponse(
            success=True,
            message="Authentication successful",
            data=result
        )
    except HTTPException as e:
        raise e
    except Exception as e:
        logger.error(f"Authentication error: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication failed"
        )

# User endpoints
@app.get("/users/me", response_model=ApiResponse)
async def get_current_user_profile(current_user: User = Depends(get_current_user)):
    """Get current user profile with coin balance"""
    db = get_database()
    coin_balance = await db.get_user_coin_balance(current_user.id)
    
    profile = UserProfile(**current_user.dict(), coin_balance=coin_balance)
    return ApiResponse(
        success=True,
        message="User profile retrieved",
        data=profile
    )

@app.patch("/users/me/type", response_model=ApiResponse)
async def update_user_type(user_type: UserType, current_user: User = Depends(get_current_user)):
    """Update user type (advertiser/earner)"""
    db = get_database()
    query = """
    UPDATE users 
    SET user_type = $1, updated_at = CURRENT_TIMESTAMP
    WHERE id = $2
    RETURNING *
    """
    updated_user = await db.database.fetch_one(query, user_type.value, current_user.id)
    
    return ApiResponse(
        success=True,
        message="User type updated successfully",
        data=User(**dict(updated_user))
    )

# Coin package endpoints
@app.get("/coin-packages", response_model=ApiResponse)
async def get_coin_packages():
    """Get available coin packages"""
    db = get_database()
    query = "SELECT * FROM coin_packages WHERE is_active = true ORDER BY price_usd"
    packages = await db.database.fetch_all(query)
    
    return ApiResponse(
        success=True,
        message="Coin packages retrieved",
        data=[CoinPackage(**dict(pkg)) for pkg in packages]
    )

# Campaign endpoints
@app.post("/campaigns", response_model=ApiResponse)
async def create_campaign(
    campaign_data: CampaignCreate,
    current_user: User = Depends(get_current_advertiser)
):
    """Create a new campaign"""
    db = get_database()
    
    # Check if user has enough coins
    user_balance = await db.get_user_coin_balance(current_user.id)
    if user_balance < campaign_data.total_budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Insufficient coin balance"
        )
    
    # Create campaign
    query = """
    INSERT INTO campaigns (
        advertiser_id, title, description, telegram_group_id, 
        telegram_group_username, reward_per_join, minimum_stay_days, 
        total_budget, max_participants
    )
    VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
    RETURNING *
    """
    campaign = await db.database.fetch_one(
        query,
        current_user.id,
        campaign_data.title,
        campaign_data.description,
        campaign_data.telegram_group_id,
        campaign_data.telegram_group_username,
        campaign_data.reward_per_join,
        campaign_data.minimum_stay_days,
        campaign_data.total_budget,
        campaign_data.max_participants
    )
    
    # Deduct budget from user's balance
    await db.create_transaction(
        user_id=current_user.id,
        transaction_type="campaign_spend",
        amount=-campaign_data.total_budget,
        reference_id=campaign["id"],
        reference_type="campaign",
        description=f"Campaign budget allocation: {campaign_data.title}"
    )
    
    return ApiResponse(
        success=True,
        message="Campaign created successfully",
        data=Campaign(**dict(campaign))
    )

@app.get("/campaigns", response_model=ApiResponse)
async def get_user_campaigns(current_user: User = Depends(get_current_advertiser)):
    """Get campaigns for current advertiser"""
    db = get_database()
    query = """
    SELECT * FROM campaigns 
    WHERE advertiser_id = $1 
    ORDER BY created_at DESC
    """
    campaigns = await db.database.fetch_all(query, current_user.id)
    
    return ApiResponse(
        success=True,
        message="Campaigns retrieved",
        data=[Campaign(**dict(c)) for c in campaigns]
    )

@app.get("/campaigns/{campaign_id}", response_model=ApiResponse)
async def get_campaign(
    campaign_id: int,
    current_user: User = Depends(get_current_advertiser)
):
    """Get specific campaign details"""
    db = get_database()
    query = """
    SELECT * FROM campaigns 
    WHERE id = $1 AND advertiser_id = $2
    """
    campaign = await db.database.fetch_one(query, campaign_id, current_user.id)
    
    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found"
        )
    
    return ApiResponse(
        success=True,
        message="Campaign retrieved",
        data=Campaign(**dict(campaign))
    )

@app.patch("/campaigns/{campaign_id}", response_model=ApiResponse)
async def update_campaign(
    campaign_id: int,
    campaign_update: CampaignUpdate,
    current_user: User = Depends(get_current_advertiser)
):
    """Update campaign details"""
    db = get_database()
    
    # Check if campaign exists and belongs to user
    check_query = "SELECT * FROM campaigns WHERE id = $1 AND advertiser_id = $2"
    existing_campaign = await db.database.fetch_one(check_query, campaign_id, current_user.id)
    
    if not existing_campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found"
        )
    
    # Build update query dynamically
    update_fields = []
    values = []
    param_count = 1
    
    for field, value in campaign_update.dict(exclude_unset=True).items():
        if value is not None:
            update_fields.append(f"{field} = ${param_count}")
            values.append(value)
            param_count += 1
    
    if not update_fields:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No fields to update"
        )
    
    update_fields.append("updated_at = CURRENT_TIMESTAMP")
    values.extend([campaign_id, current_user.id])
    
    query = f"""
    UPDATE campaigns 
    SET {', '.join(update_fields)}
    WHERE id = ${param_count} AND advertiser_id = ${param_count + 1}
    RETURNING *
    """
    
    updated_campaign = await db.database.fetch_one(query, *values)
    
    return ApiResponse(
        success=True,
        message="Campaign updated successfully",
        data=Campaign(**dict(updated_campaign))
    )

# Earner endpoints
@app.get("/tasks/available", response_model=ApiResponse)
async def get_available_tasks(current_user: User = Depends(get_current_earner)):
    """Get available join tasks for earner"""
    db = get_database()
    
    # Get campaigns that user hasn't joined yet and are active
    query = """
    SELECT c.* FROM campaigns c
    WHERE c.status = 'active'
    AND c.current_participants < COALESCE(c.max_participants, 999999)
    AND c.spent_budget + c.reward_per_join <= c.total_budget
    AND NOT EXISTS (
        SELECT 1 FROM join_tasks jt 
        WHERE jt.campaign_id = c.id AND jt.earner_id = $1
    )
    ORDER BY c.reward_per_join DESC
    """
    available_campaigns = await db.database.fetch_all(query, current_user.id)
    
    return ApiResponse(
        success=True,
        message="Available tasks retrieved",
        data=[Campaign(**dict(c)) for c in available_campaigns]
    )

@app.post("/tasks/join", response_model=ApiResponse)
async def join_campaign(
    join_data: JoinTaskCreate,
    current_user: User = Depends(get_current_earner)
):
    """Join a campaign task"""
    db = get_database()
    
    # Check if campaign exists and is active
    campaign_query = "SELECT * FROM campaigns WHERE id = $1 AND status = 'active'"
    campaign = await db.database.fetch_one(campaign_query, join_data.campaign_id)
    
    if not campaign:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Campaign not found or not active"
        )
    
    # Check if user already joined
    existing_query = "SELECT * FROM join_tasks WHERE campaign_id = $1 AND earner_id = $2"
    existing_task = await db.database.fetch_one(existing_query, join_data.campaign_id, current_user.id)
    
    if existing_task:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Already joined this campaign"
        )
    
    # Check campaign capacity and budget
    if campaign["max_participants"] and campaign["current_participants"] >= campaign["max_participants"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign is full"
        )
    
    if campaign["spent_budget"] + campaign["reward_per_join"] > campaign["total_budget"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Campaign budget exhausted"
        )
    
    # Create join task
    insert_query = """
    INSERT INTO join_tasks (campaign_id, earner_id, status)
    VALUES ($1, $2, 'pending')
    RETURNING *
    """
    join_task = await db.database.fetch_one(insert_query, join_data.campaign_id, current_user.id)
    
    return ApiResponse(
        success=True,
        message="Join task created successfully",
        data=JoinTask(**dict(join_task))
    )

@app.get("/tasks/my", response_model=ApiResponse)
async def get_my_tasks(current_user: User = Depends(get_current_earner)):
    """Get user's join tasks"""
    db = get_database()
    query = """
    SELECT jt.*, c.title as campaign_title, c.reward_per_join
    FROM join_tasks jt
    JOIN campaigns c ON jt.campaign_id = c.id
    WHERE jt.earner_id = $1
    ORDER BY jt.created_at DESC
    """
    tasks = await db.database.fetch_all(query, current_user.id)
    
    return ApiResponse(
        success=True,
        message="User tasks retrieved",
        data=[dict(task) for task in tasks]
    )

# Transaction endpoints
@app.get("/transactions", response_model=ApiResponse)
async def get_user_transactions(
    page: int = 1,
    per_page: int = 20,
    current_user: User = Depends(get_current_user)
):
    """Get user's transaction history"""
    db = get_database()
    
    offset = (page - 1) * per_page
    
    # Get transactions
    query = """
    SELECT * FROM transactions 
    WHERE user_id = $1 
    ORDER BY created_at DESC
    LIMIT $2 OFFSET $3
    """
    transactions = await db.database.fetch_all(query, current_user.id, per_page, offset)
    
    # Get total count
    count_query = "SELECT COUNT(*) FROM transactions WHERE user_id = $1"
    total = await db.database.fetch_val(count_query, current_user.id)
    
    return PaginatedResponse(
        success=True,
        data=[Transaction(**dict(t)) for t in transactions],
        total=total,
        page=page,
        per_page=per_page,
        total_pages=(total + per_page - 1) // per_page
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )

