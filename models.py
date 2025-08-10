"""
Pydantic models for GroupGrow MVP API
"""
from typing import Optional, Dict, Any, List
from datetime import datetime
from pydantic import BaseModel, Field
from enum import Enum

class UserType(str, Enum):
    ADVERTISER = "advertiser"
    EARNER = "earner"

class CampaignStatus(str, Enum):
    DRAFT = "draft"
    ACTIVE = "active"
    PAUSED = "paused"
    COMPLETED = "completed"
    CANCELLED = "cancelled"

class TransactionType(str, Enum):
    COIN_PURCHASE = "coin_purchase"
    CAMPAIGN_SPEND = "campaign_spend"
    JOIN_REWARD = "join_reward"
    WITHDRAWAL = "withdrawal"
    REFUND = "refund"
    ADMIN_ADJUSTMENT = "admin_adjustment"
    FRAUD_PENALTY = "fraud_penalty"

class PaymentProvider(str, Enum):
    STRIPE = "stripe"
    PAYPAL = "paypal"
    COINBASE = "coinbase"

class JoinTaskStatus(str, Enum):
    PENDING = "pending"
    JOINED = "joined"
    VERIFIED = "verified"
    LEFT = "left"
    FRAUD = "fraud"

class WithdrawalStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

# User models
class UserBase(BaseModel):
    telegram_id: int
    username: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    user_type: UserType

class UserCreate(UserBase):
    pass

class User(UserBase):
    id: int
    is_active: bool
    is_banned: bool
    created_at: datetime
    updated_at: datetime

class UserProfile(User):
    coin_balance: int

# Campaign models
class CampaignBase(BaseModel):
    title: str
    description: Optional[str] = None
    telegram_group_id: int
    telegram_group_username: Optional[str] = None
    reward_per_join: int = Field(gt=0)
    minimum_stay_days: int = Field(default=7, ge=1)
    total_budget: int = Field(gt=0)
    max_participants: Optional[int] = None

class CampaignCreate(CampaignBase):
    pass

class CampaignUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    reward_per_join: Optional[int] = None
    minimum_stay_days: Optional[int] = None
    max_participants: Optional[int] = None
    status: Optional[CampaignStatus] = None

class Campaign(CampaignBase):
    id: int
    advertiser_id: int
    spent_budget: int
    current_participants: int
    status: CampaignStatus
    created_at: datetime
    updated_at: datetime

# Transaction models
class TransactionBase(BaseModel):
    transaction_type: TransactionType
    amount: int
    reference_id: Optional[int] = None
    reference_type: Optional[str] = None
    description: Optional[str] = None

class Transaction(TransactionBase):
    id: int
    user_id: int
    status: str
    created_at: datetime

# Payment models
class CoinPackage(BaseModel):
    id: int
    name: str
    coins: int
    price_usd: float
    is_active: bool

class PaymentCreate(BaseModel):
    coin_package_id: int
    payment_provider: PaymentProvider

class Payment(BaseModel):
    id: int
    user_id: int
    coin_package_id: int
    payment_provider: PaymentProvider
    provider_payment_id: Optional[str]
    amount_usd: float
    coins_purchased: int
    status: str
    created_at: datetime

# Join task models
class JoinTask(BaseModel):
    id: int
    campaign_id: int
    earner_id: int
    status: JoinTaskStatus
    joined_at: Optional[datetime]
    left_at: Optional[datetime]
    payout_eligible_at: Optional[datetime]
    payout_released_at: Optional[datetime]
    fraud_flags: Dict[str, Any]
    created_at: datetime

class JoinTaskCreate(BaseModel):
    campaign_id: int

# Withdrawal models
class WithdrawalCreate(BaseModel):
    amount_coins: int = Field(gt=0)
    withdrawal_method: str
    withdrawal_details: Dict[str, Any]

class Withdrawal(BaseModel):
    id: int
    user_id: int
    amount_coins: int
    amount_usd: float
    withdrawal_method: str
    withdrawal_details: Dict[str, Any]
    status: WithdrawalStatus
    processed_at: Optional[datetime]
    failure_reason: Optional[str]
    created_at: datetime

# Response models
class ApiResponse(BaseModel):
    success: bool
    message: str
    data: Optional[Any] = None

class PaginatedResponse(BaseModel):
    success: bool
    data: List[Any]
    total: int
    page: int
    per_page: int
    total_pages: int

# Telegram auth models
class TelegramAuthData(BaseModel):
    id: int
    first_name: str
    last_name: Optional[str] = None
    username: Optional[str] = None
    photo_url: Optional[str] = None
    auth_date: int
    hash: str

