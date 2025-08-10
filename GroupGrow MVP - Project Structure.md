# GroupGrow MVP - Project Structure

This document provides a comprehensive overview of the GroupGrow MVP project structure, explaining the purpose and organization of each component.

## 📁 Directory Structure

```
groupgrow_mvp/
├── README.md                           # Main project documentation
├── DEPLOYMENT.md                       # Detailed deployment guide
├── PROJECT_STRUCTURE.md               # This file - project structure overview
├── .env.example                        # Environment variables template
├── .gitignore                          # Git ignore rules
├── docker-compose.yml                  # Docker Compose configuration
├── postman_collection.json            # Postman API collection
├── api_examples.http                   # HTTP client examples
├── todo.md                             # Development progress tracker
│
├── backend/                            # FastAPI backend application
│   ├── main.py                         # FastAPI application entry point
│   ├── database.py                     # Database connection and utilities
│   ├── models.py                       # Pydantic models for API
│   ├── auth.py                         # Authentication and authorization
│   ├── payments.py                     # Payment processing endpoints
│   ├── admin.py                        # Admin management endpoints
│   ├── withdrawals.py                  # Withdrawal processing endpoints
│   ├── celery_app.py                   # Celery configuration
│   ├── migrate.py                      # Database migration runner
│   ├── requirements.txt                # Python dependencies
│   ├── Dockerfile                      # Docker configuration for backend
│   └── background_jobs/                # Background job processors
│       ├── __init__.py                 # Package initialization
│       ├── payment_processor.py        # Payment webhook processing
│       ├── membership_verifier.py      # Telegram membership verification
│       ├── payout_releaser.py          # Reward payout processing
│       ├── fraud_detector.py           # Fraud detection and prevention
│       ├── withdrawal_processor.py     # Withdrawal request processing
│       └── refund_processor.py         # Refund handling
│
├── bot/                                # Telegram bot application
│   ├── main.py                         # Bot application entry point
│   ├── handlers.py                     # Telegram message handlers
│   ├── database.py                     # Database utilities for bot
│   ├── background_tasks.py             # Bot background processing
│   ├── requirements.txt                # Python dependencies
│   └── Dockerfile                      # Docker configuration for bot
│
├── database/                           # Database schema and migrations
│   └── migrations/                     # SQL migration files
│       └── 001_initial_schema.sql      # Initial database schema
│
├── nginx/                              # Nginx reverse proxy configuration
│   └── nginx.conf                      # Nginx configuration file
│
└── scripts/                            # Deployment and utility scripts
    ├── setup.sh                        # Development environment setup
    └── deploy.sh                       # Production deployment script
```

## 🏗️ Architecture Components

### Backend Application (`/backend/`)

The backend is built with **FastAPI** and provides a comprehensive REST API for the GroupGrow platform.

#### Core Files

- **`main.py`** - FastAPI application with all route definitions and middleware
- **`database.py`** - Database connection management using `databases` library
- **`models.py`** - Pydantic models for request/response validation
- **`auth.py`** - JWT authentication and Telegram Login Widget verification
- **`migrate.py`** - Database migration runner script

#### Feature Modules

- **`payments.py`** - Payment processing with Stripe, PayPal, and Coinbase Commerce
- **`admin.py`** - Administrative endpoints for user and campaign management
- **`withdrawals.py`** - Withdrawal request handling and processing

#### Background Jobs (`/backend/background_jobs/`)

Celery-based background processors for asynchronous tasks:

- **`payment_processor.py`** - Processes payment webhooks from providers
- **`membership_verifier.py`** - Verifies Telegram group memberships
- **`payout_releaser.py`** - Releases rewards after minimum stay period
- **`fraud_detector.py`** - Detects and handles fraudulent activities
- **`withdrawal_processor.py`** - Processes withdrawal requests to external systems
- **`refund_processor.py`** - Handles various refund scenarios

### Telegram Bot (`/bot/`)

The bot is built with **aiogram** and handles user interactions and membership verification.

#### Core Files

- **`main.py`** - Bot initialization and webhook setup
- **`handlers.py`** - Message and callback handlers for user interactions
- **`database.py`** - Database utilities specific to bot operations
- **`background_tasks.py`** - Bot-specific background processing

### Database (`/database/`)

PostgreSQL database with migration-based schema management.

#### Migration Files

- **`001_initial_schema.sql`** - Complete initial database schema with all tables

### Infrastructure (`/nginx/`, `/scripts/`)

#### Nginx Configuration

- **`nginx.conf`** - Reverse proxy configuration with SSL, rate limiting, and security headers

#### Deployment Scripts

- **`setup.sh`** - Automated development environment setup
- **`deploy.sh`** - Production deployment with health checks and rollback

## 🔧 Key Features Implementation

### 1. User Management

**Files:** `backend/main.py`, `backend/auth.py`, `backend/models.py`

- Telegram Login Widget integration
- JWT token-based authentication
- User type management (Advertiser/Earner)
- Profile management with coin balance tracking

### 2. Campaign Management

**Files:** `backend/main.py`, `backend/models.py`

- Campaign creation and management for advertisers
- Budget and participant limit controls
- Campaign status management (draft, active, paused, completed)
- Real-time campaign statistics

### 3. Task System

**Files:** `backend/main.py`, `bot/handlers.py`

- Available task discovery for earners
- Join task creation and tracking
- Telegram membership verification
- Reward calculation and distribution

### 4. Payment Processing

**Files:** `backend/payments.py`, `backend/background_jobs/payment_processor.py`

- Multi-provider payment support (Stripe, PayPal, Coinbase)
- Webhook processing for payment confirmations
- Coin package management
- Secure payment intent creation

### 5. Withdrawal System

**Files:** `backend/withdrawals.py`, `backend/background_jobs/withdrawal_processor.py`

- Multiple withdrawal methods (PayPal, bank transfer, crypto)
- Withdrawal rate management
- Processing queue with status tracking
- Automatic refund handling for failed withdrawals

### 6. Fraud Detection

**Files:** `backend/background_jobs/fraud_detector.py`

- Pattern-based fraud detection
- Automated user flagging and banning
- Suspicious activity monitoring
- Fraud incident logging and reporting

### 7. Admin Dashboard

**Files:** `backend/admin.py`

- User management and moderation
- Campaign oversight and control
- Fraud log monitoring
- Platform statistics and analytics
- Manual balance adjustments

## 🗄️ Database Schema

### Core Tables

1. **`users`** - User profiles and authentication data
2. **`campaigns`** - Advertiser campaigns with budget and targeting
3. **`join_tasks`** - Individual user participation in campaigns
4. **`transactions`** - Ledger-based coin transaction tracking
5. **`payments`** - Payment processing records
6. **`withdrawals`** - Withdrawal requests and processing
7. **`coin_packages`** - Available coin purchase packages
8. **`fraud_logs`** - Fraud detection incident logging

### Key Relationships

- Users can be advertisers (create campaigns) or earners (join campaigns)
- Campaigns belong to advertiser users and track budget/participants
- Join tasks link earners to campaigns with status tracking
- Transactions provide audit trail for all coin movements
- Payments and withdrawals reference transactions for accounting

## 🔄 Background Processing

### Celery Configuration

**File:** `backend/celery_app.py`

- Redis as message broker
- Scheduled tasks for periodic processing
- Error handling and retry logic
- Task monitoring and logging

### Job Scheduling

- **Payment Processing** - Real-time webhook processing
- **Membership Verification** - Every 5 minutes
- **Payout Release** - Every 10 minutes
- **Fraud Detection** - Every hour
- **Withdrawal Processing** - Every 15 minutes
- **Cleanup Tasks** - Daily maintenance

## 🐳 Containerization

### Docker Configuration

- **Backend Dockerfile** - Multi-stage build with security best practices
- **Bot Dockerfile** - Lightweight Python container
- **Docker Compose** - Complete development environment
- **Production Compose** - Optimized for production deployment

### Service Dependencies

- PostgreSQL database with health checks
- Redis for caching and message brokering
- Nginx reverse proxy with SSL termination
- Celery workers and beat scheduler
- Flower for Celery monitoring

## 🔒 Security Implementation

### Authentication & Authorization

- JWT tokens with configurable expiration
- Telegram Login Widget signature verification
- Role-based access control (RBAC)
- API rate limiting and request validation

### Payment Security

- Webhook signature verification for all providers
- Idempotent payment processing
- Secure credential management
- PCI compliance considerations

### Data Protection

- Environment variable-based configuration
- Database connection encryption
- Secure password hashing
- Input validation and sanitization

## 📊 Monitoring & Observability

### Logging

- Structured JSON logging
- Correlation ID tracking
- Separate log levels for different components
- Centralized log aggregation ready

### Health Checks

- API endpoint health monitoring
- Database connection verification
- Redis connectivity checks
- Service status monitoring

### Metrics

- API response time tracking
- Payment processing metrics
- User activity analytics
- System resource monitoring

## 🚀 Deployment Options

### Development

- Local Python virtual environment
- Docker Compose for full stack
- Hot reloading for development
- Debug logging and error handling

### Production

- Docker-based deployment
- Systemd service management
- Nginx reverse proxy
- SSL certificate automation
- Automated backups and monitoring

### Cloud Platforms

- AWS ECS/Fargate deployment
- Google Cloud Run compatibility
- DigitalOcean App Platform ready
- Heroku deployment support

## 📚 API Documentation

### Endpoint Categories

1. **Authentication** - Telegram login and JWT management
2. **User Management** - Profile and preferences
3. **Campaign Management** - Creation and administration
4. **Task System** - Available tasks and participation
5. **Payment Processing** - Coin purchases and transactions
6. **Withdrawal System** - Cash-out functionality
7. **Admin Interface** - Platform management

### Testing Resources

- **Postman Collection** - Complete API test suite
- **HTTP Examples** - cURL and REST client examples
- **Mock Data** - Sample requests and responses

## 🔧 Development Workflow

### Setup Process

1. Clone repository
2. Run setup script or manual installation
3. Configure environment variables
4. Run database migrations
5. Start development servers

### Testing

- Unit tests for core business logic
- Integration tests for API endpoints
- End-to-end tests for user workflows
- Load testing for performance validation

### Deployment

- Automated deployment scripts
- Health check validation
- Rollback procedures
- Monitoring setup

## 📋 Configuration Management

### Environment Variables

- Database connection strings
- API keys and secrets
- Feature flags and limits
- External service configurations

### Configuration Files

- Docker Compose environments
- Nginx server configuration
- Celery worker settings
- Logging configuration

## 🤝 Integration Points

### External Services

- **Telegram Bot API** - User authentication and messaging
- **Stripe** - Credit card payment processing
- **PayPal** - PayPal payment processing
- **Coinbase Commerce** - Cryptocurrency payments
- **Email Services** - Notifications and alerts
- **SMS Services** - Two-factor authentication

### Webhook Endpoints

- Payment provider webhooks
- Telegram bot webhooks
- Third-party service notifications
- Internal system events

## 📈 Scalability Considerations

### Horizontal Scaling

- Stateless API design
- Database connection pooling
- Redis-based session storage
- Load balancer compatibility

### Performance Optimization

- Database query optimization
- Caching strategies
- Background job processing
- CDN integration ready

### Monitoring & Alerting

- Application performance monitoring
- Error tracking and alerting
- Resource usage monitoring
- Business metrics tracking

---

This project structure provides a solid foundation for the GroupGrow MVP while maintaining flexibility for future enhancements and scaling requirements.

