"""
Payment integration module for GroupGrow MVP
Supports Stripe, PayPal, and Coinbase Commerce
"""
import os
import json
import hmac
import hashlib
from typing import Optional, Dict, Any
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Depends, status, Request, Header
from fastapi.responses import JSONResponse
import stripe
import requests
from database import get_database
from auth import get_current_user
from models import *

router = APIRouter(prefix="/payments", tags=["payments"])

# Payment provider configurations
stripe.api_key = os.getenv("STRIPE_SECRET_KEY")
PAYPAL_CLIENT_ID = os.getenv("PAYPAL_CLIENT_ID")
PAYPAL_SECRET = os.getenv("PAYPAL_SECRET")
COINBASE_API_KEY = os.getenv("COINBASE_COMMERCE_API_KEY")
COINBASE_WEBHOOK_SECRET = os.getenv("COINBASE_WEBHOOK_SECRET")

# PayPal API URLs
PAYPAL_BASE_URL = "https://api-m.sandbox.paypal.com"  # Use sandbox for testing
PAYPAL_LIVE_URL = "https://api-m.paypal.com"

@router.post("/stripe/create-payment-intent", response_model=ApiResponse)
async def create_stripe_payment_intent(
    payment_data: PaymentCreate,
    current_user: User = Depends(get_current_user)
):
    """Create Stripe payment intent for coin purchase"""
    db = get_database()
    
    # Get coin package
    package_query = "SELECT * FROM coin_packages WHERE id = $1 AND is_active = true"
    package = await db.database.fetch_one(package_query, payment_data.coin_package_id)
    
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coin package not found"
        )
    
    try:
        # Create payment record
        payment_query = """
        INSERT INTO payments (user_id, coin_package_id, payment_provider, amount_usd, coins_purchased)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING *
        """
        payment_record = await db.database.fetch_one(
            payment_query,
            current_user.id,
            payment_data.coin_package_id,
            "stripe",
            package["price_usd"],
            package["coins"]
        )
        
        # Create Stripe payment intent
        intent = stripe.PaymentIntent.create(
            amount=int(package["price_usd"] * 100),  # Convert to cents
            currency="usd",
            metadata={
                "payment_id": payment_record["id"],
                "user_id": current_user.id,
                "coin_package_id": payment_data.coin_package_id
            }
        )
        
        # Update payment record with Stripe payment intent ID
        update_query = """
        UPDATE payments 
        SET provider_payment_id = $1, webhook_data = $2
        WHERE id = $3
        """
        await db.database.execute(
            update_query,
            intent.id,
            json.dumps({"payment_intent_id": intent.id}),
            payment_record["id"]
        )
        
        return ApiResponse(
            success=True,
            message="Payment intent created",
            data={
                "client_secret": intent.client_secret,
                "payment_id": payment_record["id"]
            }
        )
        
    except stripe.error.StripeError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Stripe error: {str(e)}"
        )

@router.post("/paypal/create-order", response_model=ApiResponse)
async def create_paypal_order(
    payment_data: PaymentCreate,
    current_user: User = Depends(get_current_user)
):
    """Create PayPal order for coin purchase"""
    db = get_database()
    
    # Get coin package
    package_query = "SELECT * FROM coin_packages WHERE id = $1 AND is_active = true"
    package = await db.database.fetch_one(package_query, payment_data.coin_package_id)
    
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coin package not found"
        )
    
    try:
        # Get PayPal access token
        access_token = await _get_paypal_access_token()
        
        # Create payment record
        payment_query = """
        INSERT INTO payments (user_id, coin_package_id, payment_provider, amount_usd, coins_purchased)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING *
        """
        payment_record = await db.database.fetch_one(
            payment_query,
            current_user.id,
            payment_data.coin_package_id,
            "paypal",
            package["price_usd"],
            package["coins"]
        )
        
        # Create PayPal order
        order_data = {
            "intent": "CAPTURE",
            "purchase_units": [{
                "amount": {
                    "currency_code": "USD",
                    "value": str(package["price_usd"])
                },
                "description": f"GroupGrow Coins - {package['name']}"
            }],
            "application_context": {
                "return_url": f"{os.getenv('FRONTEND_URL', 'http://localhost:3000')}/payment/success",
                "cancel_url": f"{os.getenv('FRONTEND_URL', 'http://localhost:3000')}/payment/cancel"
            }
        }
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {access_token}"
        }
        
        response = requests.post(
            f"{PAYPAL_BASE_URL}/v2/checkout/orders",
            json=order_data,
            headers=headers
        )
        
        if response.status_code != 201:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create PayPal order"
            )
        
        order = response.json()
        
        # Update payment record with PayPal order ID
        update_query = """
        UPDATE payments 
        SET provider_payment_id = $1, webhook_data = $2
        WHERE id = $3
        """
        await db.database.execute(
            update_query,
            order["id"],
            json.dumps(order),
            payment_record["id"]
        )
        
        return ApiResponse(
            success=True,
            message="PayPal order created",
            data={
                "order_id": order["id"],
                "approval_url": next(link["href"] for link in order["links"] if link["rel"] == "approve"),
                "payment_id": payment_record["id"]
            }
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"PayPal error: {str(e)}"
        )

@router.post("/coinbase/create-charge", response_model=ApiResponse)
async def create_coinbase_charge(
    payment_data: PaymentCreate,
    current_user: User = Depends(get_current_user)
):
    """Create Coinbase Commerce charge for coin purchase"""
    db = get_database()
    
    # Get coin package
    package_query = "SELECT * FROM coin_packages WHERE id = $1 AND is_active = true"
    package = await db.database.fetch_one(package_query, payment_data.coin_package_id)
    
    if not package:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Coin package not found"
        )
    
    try:
        # Create payment record
        payment_query = """
        INSERT INTO payments (user_id, coin_package_id, payment_provider, amount_usd, coins_purchased)
        VALUES ($1, $2, $3, $4, $5)
        RETURNING *
        """
        payment_record = await db.database.fetch_one(
            payment_query,
            current_user.id,
            payment_data.coin_package_id,
            "coinbase",
            package["price_usd"],
            package["coins"]
        )
        
        # Create Coinbase charge
        charge_data = {
            "name": f"GroupGrow Coins - {package['name']}",
            "description": f"Purchase {package['coins']} coins",
            "pricing_type": "fixed_price",
            "local_price": {
                "amount": str(package["price_usd"]),
                "currency": "USD"
            },
            "metadata": {
                "payment_id": str(payment_record["id"]),
                "user_id": str(current_user.id),
                "coin_package_id": str(payment_data.coin_package_id)
            }
        }
        
        headers = {
            "Content-Type": "application/json",
            "X-CC-Api-Key": COINBASE_API_KEY,
            "X-CC-Version": "2018-03-22"
        }
        
        response = requests.post(
            "https://api.commerce.coinbase.com/charges",
            json=charge_data,
            headers=headers
        )
        
        if response.status_code != 201:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to create Coinbase charge"
            )
        
        charge = response.json()["data"]
        
        # Update payment record with Coinbase charge ID
        update_query = """
        UPDATE payments 
        SET provider_payment_id = $1, webhook_data = $2
        WHERE id = $3
        """
        await db.database.execute(
            update_query,
            charge["id"],
            json.dumps(charge),
            payment_record["id"]
        )
        
        return ApiResponse(
            success=True,
            message="Coinbase charge created",
            data={
                "charge_id": charge["id"],
                "hosted_url": charge["hosted_url"],
                "payment_id": payment_record["id"]
            }
        )
        
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Coinbase error: {str(e)}"
        )

# Webhook endpoints
@router.post("/webhooks/stripe")
async def stripe_webhook(request: Request, stripe_signature: str = Header(None)):
    """Handle Stripe webhook events"""
    payload = await request.body()
    
    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature, os.getenv("STRIPE_WEBHOOK_SECRET")
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid payload")
    except stripe.error.SignatureVerificationError:
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    if event["type"] == "payment_intent.succeeded":
        await _handle_stripe_payment_success(event["data"]["object"])
    elif event["type"] == "payment_intent.payment_failed":
        await _handle_stripe_payment_failure(event["data"]["object"])
    
    return JSONResponse(content={"status": "success"})

@router.post("/webhooks/paypal")
async def paypal_webhook(request: Request):
    """Handle PayPal webhook events"""
    payload = await request.json()
    
    # Verify PayPal webhook signature (implementation depends on PayPal setup)
    # For now, we'll process the event directly
    
    if payload.get("event_type") == "CHECKOUT.ORDER.APPROVED":
        await _handle_paypal_payment_success(payload["resource"])
    elif payload.get("event_type") == "CHECKOUT.ORDER.CANCELLED":
        await _handle_paypal_payment_failure(payload["resource"])
    
    return JSONResponse(content={"status": "success"})

@router.post("/webhooks/coinbase")
async def coinbase_webhook(request: Request, x_cc_webhook_signature: str = Header(None)):
    """Handle Coinbase Commerce webhook events"""
    payload = await request.body()
    
    # Verify Coinbase webhook signature
    if not _verify_coinbase_signature(payload, x_cc_webhook_signature):
        raise HTTPException(status_code=400, detail="Invalid signature")
    
    event = json.loads(payload)
    
    if event["type"] == "charge:confirmed":
        await _handle_coinbase_payment_success(event["data"])
    elif event["type"] == "charge:failed":
        await _handle_coinbase_payment_failure(event["data"])
    
    return JSONResponse(content={"status": "success"})

# Helper functions
async def _get_paypal_access_token() -> str:
    """Get PayPal access token"""
    auth = (PAYPAL_CLIENT_ID, PAYPAL_SECRET)
    headers = {"Accept": "application/json", "Accept-Language": "en_US"}
    data = {"grant_type": "client_credentials"}
    
    response = requests.post(
        f"{PAYPAL_BASE_URL}/v1/oauth2/token",
        headers=headers,
        data=data,
        auth=auth
    )
    
    if response.status_code != 200:
        raise Exception("Failed to get PayPal access token")
    
    return response.json()["access_token"]

async def _handle_stripe_payment_success(payment_intent: Dict[str, Any]):
    """Handle successful Stripe payment"""
    db = get_database()
    payment_id = payment_intent["metadata"]["payment_id"]
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'completed', updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    RETURNING *
    """
    payment = await db.database.fetch_one(update_query, int(payment_id))
    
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

async def _handle_stripe_payment_failure(payment_intent: Dict[str, Any]):
    """Handle failed Stripe payment"""
    db = get_database()
    payment_id = payment_intent["metadata"]["payment_id"]
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'failed', updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    """
    await db.database.execute(update_query, int(payment_id))

async def _handle_paypal_payment_success(order: Dict[str, Any]):
    """Handle successful PayPal payment"""
    db = get_database()
    
    # Find payment by PayPal order ID
    payment_query = "SELECT * FROM payments WHERE provider_payment_id = $1"
    payment = await db.database.fetch_one(payment_query, order["id"])
    
    if payment:
        # Update payment status
        update_query = """
        UPDATE payments 
        SET status = 'completed', updated_at = CURRENT_TIMESTAMP
        WHERE id = $1
        """
        await db.database.execute(update_query, payment["id"])
        
        # Add coins to user's balance
        await db.create_transaction(
            user_id=payment["user_id"],
            transaction_type="coin_purchase",
            amount=payment["coins_purchased"],
            reference_id=payment["id"],
            reference_type="payment",
            description=f"Coin purchase via PayPal: {payment['coins_purchased']} coins"
        )

async def _handle_paypal_payment_failure(order: Dict[str, Any]):
    """Handle failed PayPal payment"""
    db = get_database()
    
    # Find payment by PayPal order ID
    payment_query = "SELECT * FROM payments WHERE provider_payment_id = $1"
    payment = await db.database.fetch_one(payment_query, order["id"])
    
    if payment:
        # Update payment status
        update_query = """
        UPDATE payments 
        SET status = 'failed', updated_at = CURRENT_TIMESTAMP
        WHERE id = $1
        """
        await db.database.execute(update_query, payment["id"])

async def _handle_coinbase_payment_success(charge: Dict[str, Any]):
    """Handle successful Coinbase payment"""
    db = get_database()
    payment_id = charge["metadata"]["payment_id"]
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'completed', updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    RETURNING *
    """
    payment = await db.database.fetch_one(update_query, int(payment_id))
    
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

async def _handle_coinbase_payment_failure(charge: Dict[str, Any]):
    """Handle failed Coinbase payment"""
    db = get_database()
    payment_id = charge["metadata"]["payment_id"]
    
    # Update payment status
    update_query = """
    UPDATE payments 
    SET status = 'failed', updated_at = CURRENT_TIMESTAMP
    WHERE id = $1
    """
    await db.database.execute(update_query, int(payment_id))

def _verify_coinbase_signature(payload: bytes, signature: str) -> bool:
    """Verify Coinbase webhook signature"""
    if not COINBASE_WEBHOOK_SECRET or not signature:
        return False
    
    expected_signature = hmac.new(
        COINBASE_WEBHOOK_SECRET.encode(),
        payload,
        hashlib.sha256
    ).hexdigest()
    
    return hmac.compare_digest(signature, expected_signature)

