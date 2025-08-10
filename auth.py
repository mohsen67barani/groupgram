"""
Authentication module for GroupGrow MVP
Handles Telegram Login Widget authentication
"""
import os
import hashlib
import hmac
from typing import Optional, Dict, Any
from datetime import datetime, timedelta
from jose import JWTError, jwt
from fastapi import HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from models import TelegramAuthData, User
from database import get_database

# JWT settings
SECRET_KEY = os.getenv("JWT_SECRET_KEY", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30 * 24 * 60  # 30 days

security = HTTPBearer()

def verify_telegram_auth(auth_data: Dict[str, Any], bot_token: str) -> bool:
    """
    Verify Telegram Login Widget authentication data
    """
    check_hash = auth_data.pop('hash', '')
    data_check_string = '\n'.join([f"{k}={v}" for k, v in sorted(auth_data.items())])
    
    secret_key = hashlib.sha256(bot_token.encode()).digest()
    calculated_hash = hmac.new(secret_key, data_check_string.encode(), hashlib.sha256).hexdigest()
    
    # Check if hash matches
    if calculated_hash != check_hash:
        return False
    
    # Check if auth_date is not too old (24 hours)
    auth_date = int(auth_data.get('auth_date', 0))
    current_time = int(datetime.now().timestamp())
    if current_time - auth_date > 86400:  # 24 hours
        return False
    
    return True

def create_access_token(data: Dict[str, Any], expires_delta: Optional[timedelta] = None):
    """Create JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def verify_token(token: str) -> Dict[str, Any]:
    """Verify JWT token and return payload"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)) -> User:
    """Get current authenticated user"""
    payload = verify_token(credentials.credentials)
    user_id = payload.get("user_id")
    
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials"
        )
    
    db = get_database()
    query = "SELECT * FROM users WHERE id = $1 AND is_active = true"
    user_data = await db.database.fetch_one(query, user_id)
    
    if user_data is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive"
        )
    
    return User(**dict(user_data))

async def get_current_advertiser(current_user: User = Depends(get_current_user)) -> User:
    """Get current user and ensure they are an advertiser"""
    if current_user.user_type != "advertiser":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Advertiser access required"
        )
    return current_user

async def get_current_earner(current_user: User = Depends(get_current_user)) -> User:
    """Get current user and ensure they are an earner"""
    if current_user.user_type != "earner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Earner access required"
        )
    return current_user

async def authenticate_telegram_user(auth_data: TelegramAuthData) -> Dict[str, Any]:
    """
    Authenticate user with Telegram data and return user info + token
    """
    bot_token = os.getenv("TELEGRAM_LOGIN_WIDGET_TOKEN")
    if not bot_token:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Telegram bot token not configured"
        )
    
    # Convert to dict for verification
    auth_dict = auth_data.dict()
    
    # Verify Telegram authentication
    if not verify_telegram_auth(auth_dict, bot_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Telegram authentication"
        )
    
    db = get_database()
    
    # Check if user exists
    query = "SELECT * FROM users WHERE telegram_id = $1"
    existing_user = await db.database.fetch_one(query, auth_data.id)
    
    if existing_user:
        # Update user info
        update_query = """
        UPDATE users 
        SET username = $2, first_name = $3, last_name = $4, updated_at = CURRENT_TIMESTAMP
        WHERE telegram_id = $1
        RETURNING *
        """
        user_data = await db.database.fetch_one(
            update_query, auth_data.id, auth_data.username, 
            auth_data.first_name, auth_data.last_name
        )
    else:
        # Create new user (default to earner, can be changed later)
        insert_query = """
        INSERT INTO users (telegram_id, username, first_name, last_name, user_type)
        VALUES ($1, $2, $3, $4, 'earner')
        RETURNING *
        """
        user_data = await db.database.fetch_one(
            insert_query, auth_data.id, auth_data.username,
            auth_data.first_name, auth_data.last_name
        )
    
    user = User(**dict(user_data))
    
    # Create access token
    access_token = create_access_token(data={"user_id": user.id})
    
    return {
        "user": user,
        "access_token": access_token,
        "token_type": "bearer"
    }

