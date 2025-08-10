# GroupGrow MVP - Telegram Mini-App

GroupGrow is a comprehensive Telegram mini-app platform that connects advertisers with earners through a coin-based reward system. Advertisers can promote their Telegram groups/channels by rewarding users with coins, while earners can join groups and earn coins that can be withdrawn as real money.

## 🏗️ Architecture Overview

The GroupGrow MVP consists of three main components:

1. **Backend API** (FastAPI) - Handles authentication, campaign management, payments, and withdrawals
2. **Telegram Bot** (aiogram) - Manages user interactions and membership verification
3. **Background Jobs** (Celery) - Processes payments, verifications, fraud detection, and payouts

## 🚀 Features

### For Advertisers
- **Campaign Creation**: Create targeted campaigns for Telegram group growth
- **Coin Management**: Purchase coins through multiple payment providers (Stripe, PayPal, Coinbase)
- **Real-time Analytics**: Track campaign performance and member engagement
- **Budget Control**: Set spending limits and reward amounts per join
- **Anti-fraud Protection**: Built-in fraud detection and prevention systems

### For Earners
- **Task Discovery**: Browse available campaigns and earning opportunities
- **Automatic Verification**: Join verification through Telegram bot integration
- **Flexible Withdrawals**: Multiple withdrawal methods (PayPal, bank transfer, crypto)
- **Transparent Tracking**: Real-time balance updates and transaction history
- **Fair Rewards**: Minimum stay requirements ensure quality engagement

### Platform Features
- **Ledger-based Accounting**: All coin transactions tracked with full audit trail
- **Multi-payment Support**: Stripe, PayPal, and Coinbase Commerce integration
- **Fraud Detection**: Advanced pattern recognition and automated response
- **Admin Dashboard**: Comprehensive moderation and oversight tools
- **Scalable Architecture**: Built for high-volume transaction processing

## 📋 Prerequisites

Before setting up GroupGrow MVP, ensure you have the following installed:

- **Python 3.11+**
- **PostgreSQL 13+**
- **Redis 6+**
- **Node.js 18+** (for frontend development)

### External Service Accounts

You'll need accounts and API keys for:

- **Telegram Bot API** - Create a bot via @BotFather
- **Stripe** - Payment processing
- **PayPal Developer** - PayPal payments
- **Coinbase Commerce** - Cryptocurrency payments

## 🛠️ Installation & Setup

### 1. Clone and Setup Project

```bash
git clone <repository-url>
cd groupgrow_mvp

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install backend dependencies
cd backend
pip install -r requirements.txt

# Install bot dependencies
cd ../bot
pip install -r requirements.txt
```

### 2. Database Setup

```bash
# Create PostgreSQL database
createdb groupgrow

# Set up environment variables
cp .env.example .env
# Edit .env with your database credentials and API keys

# Run database migrations
cd backend
python migrate.py
```

### 3. Environment Configuration

Edit the `.env` file with your configuration:

```env
# Database
DATABASE_URL=postgresql://username:password@localhost:5432/groupgrow

# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_LOGIN_WIDGET_TOKEN=your_login_widget_token

# Security
JWT_SECRET_KEY=your_secure_jwt_secret_key

# Payment Providers
STRIPE_SECRET_KEY=sk_test_your_stripe_secret_key
STRIPE_WEBHOOK_SECRET=whsec_your_stripe_webhook_secret
PAYPAL_CLIENT_ID=your_paypal_client_id
PAYPAL_SECRET=your_paypal_secret
COINBASE_COMMERCE_API_KEY=your_coinbase_api_key
COINBASE_WEBHOOK_SECRET=your_coinbase_webhook_secret

# Application
FRONTEND_URL=http://localhost:3000
REDIS_URL=redis://localhost:6379
```

### 4. Start Services

#### Backend API
```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

#### Telegram Bot
```bash
cd bot
python main.py
```

#### Background Jobs (Celery)
```bash
cd backend

# Start Celery worker
celery -A celery_app worker --loglevel=info

# Start Celery beat (scheduler) - in separate terminal
celery -A celery_app beat --loglevel=info
```

#### Redis (if not running as service)
```bash
redis-server
```

## 📚 API Documentation

The GroupGrow API provides comprehensive endpoints for managing users, campaigns, payments, and withdrawals. All endpoints return JSON responses with consistent structure.

### Base URL
```
http://localhost:8000
```

### Authentication

Most endpoints require authentication using JWT tokens obtained through Telegram Login Widget.

**Headers:**
```
Authorization: Bearer <jwt_token>
Content-Type: application/json
```

### Response Format

All API responses follow this structure:

```json
{
  "success": true,
  "message": "Operation completed successfully",
  "data": { ... }
}
```

For paginated responses:

```json
{
  "success": true,
  "data": [...],
  "total": 100,
  "page": 1,
  "per_page": 20,
  "total_pages": 5
}
```

## 🔧 API Endpoints Reference

### Authentication Endpoints

#### POST /auth/telegram
Authenticate user with Telegram Login Widget data.

**Request Body:**
```json
{
  "id": 123456789,
  "first_name": "John",
  "last_name": "Doe",
  "username": "johndoe",
  "auth_date": 1640995200,
  "hash": "telegram_hash_here"
}
```

**Response:**
```json
{
  "success": true,
  "message": "Authentication successful",
  "data": {
    "user": {
      "id": 1,
      "telegram_id": 123456789,
      "username": "johndoe",
      "first_name": "John",
      "last_name": "Doe",
      "user_type": "earner",
      "is_active": true,
      "is_banned": false,
      "created_at": "2024-01-01T00:00:00Z",
      "updated_at": "2024-01-01T00:00:00Z"
    },
    "access_token": "eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9...",
    "token_type": "bearer"
  }
}
```

### User Management Endpoints

#### GET /users/me
Get current user profile with coin balance.

**Response:**
```json
{
  "success": true,
  "message": "User profile retrieved",
  "data": {
    "id": 1,
    "telegram_id": 123456789,
    "username": "johndoe",
    "first_name": "John",
    "last_name": "Doe",
    "user_type": "earner",
    "is_active": true,
    "is_banned": false,
    "coin_balance": 1500,
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z"
  }
}
```

#### PATCH /users/me/type
Update user type (advertiser/earner).

**Request Body:**
```json
{
  "user_type": "advertiser"
}
```

### Campaign Management Endpoints

#### POST /campaigns
Create a new campaign (Advertiser only).

**Request Body:**
```json
{
  "title": "Join Our Tech Community",
  "description": "A vibrant community for tech enthusiasts",
  "telegram_group_id": -1001234567890,
  "telegram_group_username": "techcommunity",
  "reward_per_join": 50,
  "minimum_stay_days": 7,
  "total_budget": 5000,
  "max_participants": 100
}
```

**Response:**
```json
{
  "success": true,
  "message": "Campaign created successfully",
  "data": {
    "id": 1,
    "advertiser_id": 1,
    "title": "Join Our Tech Community",
    "description": "A vibrant community for tech enthusiasts",
    "telegram_group_id": -1001234567890,
    "telegram_group_username": "techcommunity",
    "reward_per_join": 50,
    "minimum_stay_days": 7,
    "total_budget": 5000,
    "spent_budget": 0,
    "max_participants": 100,
    "current_participants": 0,
    "status": "draft",
    "created_at": "2024-01-01T00:00:00Z",
    "updated_at": "2024-01-01T00:00:00Z"
  }
}
```

#### GET /campaigns
Get campaigns for current advertiser.

#### GET /campaigns/{campaign_id}
Get specific campaign details.

#### PATCH /campaigns/{campaign_id}
Update campaign details.

**Request Body:**
```json
{
  "title": "Updated Campaign Title",
  "status": "active"
}
```

### Earner Task Endpoints

#### GET /tasks/available
Get available join tasks for earner.

**Response:**
```json
{
  "success": true,
  "message": "Available tasks retrieved",
  "data": [
    {
      "id": 1,
      "title": "Join Our Tech Community",
      "description": "A vibrant community for tech enthusiasts",
      "reward_per_join": 50,
      "minimum_stay_days": 7,
      "current_participants": 25,
      "max_participants": 100,
      "status": "active"
    }
  ]
}
```

#### POST /tasks/join
Join a campaign task.

**Request Body:**
```json
{
  "campaign_id": 1
}
```

#### GET /tasks/my
Get user's join tasks with status.

### Payment Endpoints

#### GET /coin-packages
Get available coin packages.

**Response:**
```json
{
  "success": true,
  "message": "Coin packages retrieved",
  "data": [
    {
      "id": 1,
      "name": "Starter Pack",
      "coins": 100,
      "price_usd": 9.99,
      "is_active": true
    },
    {
      "id": 2,
      "name": "Growth Pack",
      "coins": 500,
      "price_usd": 39.99,
      "is_active": true
    }
  ]
}
```

#### POST /payments/stripe/create-payment-intent
Create Stripe payment intent.

**Request Body:**
```json
{
  "coin_package_id": 1,
  "payment_provider": "stripe"
}
```

#### POST /payments/paypal/create-order
Create PayPal order.

#### POST /payments/coinbase/create-charge
Create Coinbase Commerce charge.

### Withdrawal Endpoints

#### GET /withdrawals/rates
Get current withdrawal rates and fees.

**Response:**
```json
{
  "success": true,
  "message": "Withdrawal rates retrieved",
  "data": {
    "coin_to_usd_rate": 0.01,
    "minimum_withdrawal_coins": 1000,
    "withdrawal_fee_percentage": 0.05,
    "minimum_withdrawal_usd": 10.0
  }
}
```

#### POST /withdrawals
Create withdrawal request.

**Request Body:**
```json
{
  "amount_coins": 2000,
  "withdrawal_method": "paypal",
  "withdrawal_details": {
    "email": "user@example.com"
  }
}
```

#### GET /withdrawals
Get user's withdrawal history.

#### GET /withdrawals/{withdrawal_id}
Get specific withdrawal details.

#### PATCH /withdrawals/{withdrawal_id}/cancel
Cancel pending withdrawal.

### Transaction Endpoints

#### GET /transactions
Get user's transaction history with pagination.

**Query Parameters:**
- `page` (default: 1)
- `per_page` (default: 20)

### Admin Endpoints

#### GET /admin/users
Get all users (Admin only).

#### PATCH /admin/users/{user_id}/ban
Ban or unban user.

#### GET /admin/campaigns
Get all campaigns.

#### PATCH /admin/campaigns/{campaign_id}/status
Update campaign status.

#### GET /admin/fraud-logs
Get fraud detection logs.

#### POST /admin/users/{user_id}/adjust-balance
Manually adjust user balance.

#### GET /admin/stats
Get platform statistics.

## 🧪 Testing with cURL

Here are example cURL commands for testing the API:

### Authentication
```bash
curl -X POST http://localhost:8000/auth/telegram \
  -H "Content-Type: application/json" \
  -d '{
    "id": 123456789,
    "first_name": "John",
    "last_name": "Doe",
    "username": "johndoe",
    "auth_date": 1640995200,
    "hash": "your_telegram_hash"
  }'
```

### Get User Profile
```bash
curl -X GET http://localhost:8000/users/me \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

### Create Campaign
```bash
curl -X POST http://localhost:8000/campaigns \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Join Our Community",
    "description": "Great community for developers",
    "telegram_group_id": -1001234567890,
    "reward_per_join": 50,
    "minimum_stay_days": 7,
    "total_budget": 5000
  }'
```

### Get Available Tasks
```bash
curl -X GET http://localhost:8000/tasks/available \
  -H "Authorization: Bearer YOUR_JWT_TOKEN"
```

### Join Campaign
```bash
curl -X POST http://localhost:8000/tasks/join \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "campaign_id": 1
  }'
```

### Create Withdrawal
```bash
curl -X POST http://localhost:8000/withdrawals \
  -H "Authorization: Bearer YOUR_JWT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "amount_coins": 1000,
    "withdrawal_method": "paypal",
    "withdrawal_details": {
      "email": "user@example.com"
    }
  }'
```

## 🤖 Telegram Bot Commands

The GroupGrow bot supports the following commands:

- `/start` - Welcome message and registration
- `/help` - Show available commands and help
- `/campaigns` - View available earning campaigns
- `/balance` - Check coin balance (redirects to web app)
- `/profile` - View profile (redirects to web app)

## 🔄 Background Jobs

The system includes several background job processors:

### PaymentWebhookProcessor
- Processes Stripe, PayPal, and Coinbase webhook events
- Updates payment status and credits coins to user accounts
- Handles payment failures and refunds

### MembershipVerifier
- Verifies user memberships in Telegram groups
- Updates join task status based on actual membership
- Handles membership timeouts and failures

### PayoutReleaser
- Releases payouts for eligible join tasks
- Processes rewards after minimum stay period
- Updates campaign budgets and completion status

### FraudDetector
- Detects suspicious patterns and fraudulent activities
- Monitors rapid join/leave behaviors
- Flags users for manual review when necessary

### WithdrawalProcessor
- Processes withdrawal requests to external payment systems
- Handles PayPal, bank transfer, and cryptocurrency withdrawals
- Manages withdrawal failures and refunds

### RefundProcessor
- Processes refunds for various scenarios
- Handles campaign cancellations and unused budgets
- Manages fraud-related refunds and compensations

## 🚀 Deployment

### Production Environment Setup

1. **Database**: Use managed PostgreSQL service (AWS RDS, Google Cloud SQL)
2. **Redis**: Use managed Redis service (AWS ElastiCache, Redis Cloud)
3. **Application**: Deploy on container platform (Docker, Kubernetes)
4. **Background Jobs**: Run Celery workers as separate services
5. **Monitoring**: Set up logging and monitoring (Sentry, DataDog)

### Environment Variables for Production

```env
# Use production database URLs
DATABASE_URL=postgresql://user:pass@prod-db:5432/groupgrow
REDIS_URL=redis://prod-redis:6379

# Use production payment provider credentials
STRIPE_SECRET_KEY=sk_live_...
PAYPAL_BASE_URL=https://api-m.paypal.com

# Set secure JWT secret
JWT_SECRET_KEY=your_very_secure_production_secret

# Configure production URLs
FRONTEND_URL=https://your-domain.com
```

### Docker Deployment

Create `docker-compose.yml`:

```yaml
version: '3.8'
services:
  db:
    image: postgres:13
    environment:
      POSTGRES_DB: groupgrow
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: password
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:6-alpine

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    depends_on:
      - db
      - redis
    environment:
      - DATABASE_URL=postgresql://postgres:password@db:5432/groupgrow
      - REDIS_URL=redis://redis:6379

  bot:
    build: ./bot
    depends_on:
      - db
      - redis
    environment:
      - DATABASE_URL=postgresql://postgres:password@db:5432/groupgrow

  celery:
    build: ./backend
    command: celery -A celery_app worker --loglevel=info
    depends_on:
      - db
      - redis
    environment:
      - DATABASE_URL=postgresql://postgres:password@db:5432/groupgrow
      - REDIS_URL=redis://redis:6379

volumes:
  postgres_data:
```

## 🔒 Security Considerations

### Authentication & Authorization
- JWT tokens with configurable expiration
- Telegram Login Widget verification
- Role-based access control (Advertiser/Earner/Admin)

### Payment Security
- Webhook signature verification for all payment providers
- Idempotent payment processing to prevent double-spending
- Secure storage of payment provider credentials

### Fraud Prevention
- Real-time fraud detection algorithms
- Automated user flagging and temporary bans
- Transaction audit trails for compliance

### Data Protection
- Encrypted database connections
- Secure environment variable management
- Regular security audits and updates

## 📊 Monitoring & Analytics

### Key Metrics to Monitor
- **User Growth**: New registrations, active users
- **Campaign Performance**: Creation rate, completion rate
- **Financial Metrics**: Revenue, payouts, fraud losses
- **System Health**: API response times, error rates

### Logging
- Structured logging with correlation IDs
- Separate log levels for different components
- Centralized log aggregation for production

### Alerts
- Payment processing failures
- High fraud detection rates
- System performance degradation
- Database connection issues

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the LICENSE file for details.

## 🆘 Support

For support and questions:
- Create an issue in the GitHub repository
- Contact the development team
- Check the documentation and FAQ

## 🔄 Version History

### v1.0.0 (MVP)
- Initial release with core functionality
- Telegram bot integration
- Payment provider support (Stripe, PayPal, Coinbase)
- Basic fraud detection
- Admin dashboard

### Planned Features
- Advanced analytics dashboard
- Mobile app integration
- Additional payment methods
- Enhanced fraud detection
- Gamification features
- Multi-language support

---

**Built with ❤️ by the GroupGrow Team**

