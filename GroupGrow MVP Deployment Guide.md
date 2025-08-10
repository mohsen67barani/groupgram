# GroupGrow MVP Deployment Guide

This guide provides comprehensive instructions for deploying GroupGrow MVP in various environments, from local development to production.

## 📋 Table of Contents

1. [Prerequisites](#prerequisites)
2. [Local Development Setup](#local-development-setup)
3. [Docker Development Setup](#docker-development-setup)
4. [Production Deployment](#production-deployment)
5. [Cloud Deployment Options](#cloud-deployment-options)
6. [Monitoring and Maintenance](#monitoring-and-maintenance)
7. [Troubleshooting](#troubleshooting)

## 🔧 Prerequisites

### System Requirements

**Minimum Requirements:**
- CPU: 2 cores
- RAM: 4GB
- Storage: 20GB SSD
- OS: Ubuntu 20.04+ / CentOS 8+ / macOS 10.15+ / Windows 10+

**Recommended for Production:**
- CPU: 4+ cores
- RAM: 8GB+
- Storage: 50GB+ SSD
- OS: Ubuntu 22.04 LTS

### Software Dependencies

**Required:**
- Python 3.11+
- PostgreSQL 13+
- Redis 6+
- Git

**Optional but Recommended:**
- Docker & Docker Compose
- Nginx (for production)
- SSL certificates (for HTTPS)

### External Services

You'll need accounts and API keys for:

1. **Telegram Bot API**
   - Create bot via [@BotFather](https://t.me/botfather)
   - Get bot token and set up webhook

2. **Payment Providers**
   - Stripe: [Dashboard](https://dashboard.stripe.com/)
   - PayPal: [Developer Portal](https://developer.paypal.com/)
   - Coinbase Commerce: [Dashboard](https://commerce.coinbase.com/)

3. **Optional Services**
   - Sentry (error tracking)
   - DataDog/New Relic (monitoring)
   - AWS S3 (file storage)

## 🏠 Local Development Setup

### 1. Quick Setup with Script

```bash
# Clone repository
git clone <repository-url>
cd groupgrow_mvp

# Run setup script
./scripts/setup.sh
```

### 2. Manual Setup

#### Step 1: Environment Setup

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r backend/requirements.txt
pip install -r bot/requirements.txt
```

#### Step 2: Database Setup

```bash
# Install PostgreSQL (Ubuntu/Debian)
sudo apt update
sudo apt install postgresql postgresql-contrib

# Create database
sudo -u postgres createdb groupgrow
sudo -u postgres createuser --interactive groupgrow_user

# Set password for user
sudo -u postgres psql
ALTER USER groupgrow_user PASSWORD 'your_password';
GRANT ALL PRIVILEGES ON DATABASE groupgrow TO groupgrow_user;
\q
```

#### Step 3: Redis Setup

```bash
# Install Redis (Ubuntu/Debian)
sudo apt install redis-server

# Start Redis
sudo systemctl start redis-server
sudo systemctl enable redis-server
```

#### Step 4: Configuration

```bash
# Copy environment file
cp .env.example .env

# Edit configuration
nano .env
```

**Required Environment Variables:**

```env
# Database
DATABASE_URL=postgresql://groupgrow_user:your_password@localhost:5432/groupgrow

# Telegram
TELEGRAM_BOT_TOKEN=your_bot_token_from_botfather
TELEGRAM_LOGIN_WIDGET_TOKEN=your_login_widget_token

# Security
JWT_SECRET_KEY=your_secure_jwt_secret_key_here

# Payment Providers (use test keys for development)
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

#### Step 5: Database Migration

```bash
cd backend
python migrate.py
cd ..
```

#### Step 6: Start Services

**Terminal 1 - Backend API:**
```bash
cd backend
uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

**Terminal 2 - Telegram Bot:**
```bash
cd bot
python main.py
```

**Terminal 3 - Celery Worker:**
```bash
cd backend
celery -A celery_app worker --loglevel=info
```

**Terminal 4 - Celery Beat (Scheduler):**
```bash
cd backend
celery -A celery_app beat --loglevel=info
```

### 3. Verification

Test your setup:

```bash
# Check API health
curl http://localhost:8000/health

# Check if services are running
ps aux | grep -E "(uvicorn|celery|python.*main.py)"

# Check logs
tail -f logs/*.log
```

## 🐳 Docker Development Setup

### 1. Prerequisites

```bash
# Install Docker and Docker Compose
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

### 2. Configuration

```bash
# Copy environment file
cp .env.example .env

# Edit with your API keys
nano .env
```

### 3. Start Services

```bash
# Build and start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Check status
docker-compose ps
```

### 4. Database Migration

```bash
# Run migrations
docker-compose exec backend python migrate.py
```

### 5. Useful Docker Commands

```bash
# Stop services
docker-compose down

# Rebuild services
docker-compose build --no-cache

# View specific service logs
docker-compose logs -f backend

# Execute commands in containers
docker-compose exec backend bash
docker-compose exec db psql -U postgres groupgrow

# Scale services
docker-compose up -d --scale celery_worker=3
```

## 🚀 Production Deployment

### 1. Server Preparation

#### Ubuntu 22.04 LTS Setup

```bash
# Update system
sudo apt update && sudo apt upgrade -y

# Install required packages
sudo apt install -y \
    git \
    curl \
    wget \
    unzip \
    nginx \
    certbot \
    python3-certbot-nginx \
    postgresql \
    postgresql-contrib \
    redis-server \
    python3.11 \
    python3.11-venv \
    python3-pip

# Install Docker
curl -fsSL https://get.docker.com -o get-docker.sh
sh get-docker.sh
sudo usermod -aG docker $USER

# Install Docker Compose
sudo curl -L "https://github.com/docker/compose/releases/download/v2.20.0/docker-compose-$(uname -s)-$(uname -m)" -o /usr/local/bin/docker-compose
sudo chmod +x /usr/local/bin/docker-compose
```

### 2. Application Deployment

#### Option A: Docker Deployment (Recommended)

```bash
# Clone repository
git clone <repository-url>
cd groupgrow_mvp

# Set up production environment
cp .env.example .env
nano .env  # Configure with production values

# Deploy with script
./scripts/deploy.sh production
```

#### Option B: Manual Deployment

```bash
# Create application user
sudo useradd -m -s /bin/bash groupgrow
sudo usermod -aG sudo groupgrow

# Switch to application user
sudo su - groupgrow

# Clone and setup
git clone <repository-url>
cd groupgrow_mvp

# Setup virtual environment
python3.11 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
pip install -r bot/requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with production values

# Run migrations
cd backend && python migrate.py && cd ..

# Create systemd services (see below)
```

### 3. Systemd Services

Create service files for production:

#### Backend Service

```bash
sudo nano /etc/systemd/system/groupgrow-backend.service
```

```ini
[Unit]
Description=GroupGrow Backend API
After=network.target postgresql.service redis.service

[Service]
Type=exec
User=groupgrow
Group=groupgrow
WorkingDirectory=/home/groupgrow/groupgrow_mvp/backend
Environment=PATH=/home/groupgrow/groupgrow_mvp/venv/bin
ExecStart=/home/groupgrow/groupgrow_mvp/venv/bin/uvicorn main:app --host 0.0.0.0 --port 8000
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

#### Bot Service

```bash
sudo nano /etc/systemd/system/groupgrow-bot.service
```

```ini
[Unit]
Description=GroupGrow Telegram Bot
After=network.target postgresql.service

[Service]
Type=exec
User=groupgrow
Group=groupgrow
WorkingDirectory=/home/groupgrow/groupgrow_mvp/bot
Environment=PATH=/home/groupgrow/groupgrow_mvp/venv/bin
ExecStart=/home/groupgrow/groupgrow_mvp/venv/bin/python main.py
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

#### Celery Worker Service

```bash
sudo nano /etc/systemd/system/groupgrow-celery.service
```

```ini
[Unit]
Description=GroupGrow Celery Worker
After=network.target redis.service

[Service]
Type=exec
User=groupgrow
Group=groupgrow
WorkingDirectory=/home/groupgrow/groupgrow_mvp/backend
Environment=PATH=/home/groupgrow/groupgrow_mvp/venv/bin
ExecStart=/home/groupgrow/groupgrow_mvp/venv/bin/celery -A celery_app worker --loglevel=info
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

#### Celery Beat Service

```bash
sudo nano /etc/systemd/system/groupgrow-celery-beat.service
```

```ini
[Unit]
Description=GroupGrow Celery Beat Scheduler
After=network.target redis.service

[Service]
Type=exec
User=groupgrow
Group=groupgrow
WorkingDirectory=/home/groupgrow/groupgrow_mvp/backend
Environment=PATH=/home/groupgrow/groupgrow_mvp/venv/bin
ExecStart=/home/groupgrow/groupgrow_mvp/venv/bin/celery -A celery_app beat --loglevel=info
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

#### Enable and Start Services

```bash
# Reload systemd
sudo systemctl daemon-reload

# Enable services
sudo systemctl enable groupgrow-backend
sudo systemctl enable groupgrow-bot
sudo systemctl enable groupgrow-celery
sudo systemctl enable groupgrow-celery-beat

# Start services
sudo systemctl start groupgrow-backend
sudo systemctl start groupgrow-bot
sudo systemctl start groupgrow-celery
sudo systemctl start groupgrow-celery-beat

# Check status
sudo systemctl status groupgrow-backend
sudo systemctl status groupgrow-bot
sudo systemctl status groupgrow-celery
sudo systemctl status groupgrow-celery-beat
```

### 4. Nginx Configuration

```bash
sudo nano /etc/nginx/sites-available/groupgrow
```

```nginx
server {
    listen 80;
    server_name your-domain.com www.your-domain.com;
    
    # Redirect HTTP to HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com www.your-domain.com;
    
    # SSL Configuration
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512:ECDHE-RSA-AES256-GCM-SHA384:DHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers off;
    
    # Security Headers
    add_header Strict-Transport-Security "max-age=63072000" always;
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";
    
    # Rate Limiting
    limit_req_zone $binary_remote_addr zone=api:10m rate=10r/s;
    limit_req_zone $binary_remote_addr zone=webhook:10m rate=100r/s;
    
    # API Endpoints
    location /api/ {
        limit_req zone=api burst=20 nodelay;
        
        proxy_pass http://127.0.0.1:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }
    
    # Webhook Endpoints
    location /payments/webhooks/ {
        limit_req zone=webhook burst=50 nodelay;
        
        proxy_pass http://127.0.0.1:8000/payments/webhooks/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        proxy_pass_request_headers on;
    }
    
    # Health Check
    location /health {
        proxy_pass http://127.0.0.1:8000/health;
        access_log off;
    }
    
    # Default
    location / {
        proxy_pass http://127.0.0.1:8000/;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

#### Enable Nginx Site

```bash
# Enable site
sudo ln -s /etc/nginx/sites-available/groupgrow /etc/nginx/sites-enabled/

# Test configuration
sudo nginx -t

# Restart Nginx
sudo systemctl restart nginx
```

### 5. SSL Certificate

```bash
# Install SSL certificate
sudo certbot --nginx -d your-domain.com -d www.your-domain.com

# Test auto-renewal
sudo certbot renew --dry-run
```

### 6. Firewall Configuration

```bash
# Configure UFW
sudo ufw allow ssh
sudo ufw allow 'Nginx Full'
sudo ufw enable

# Check status
sudo ufw status
```

## ☁️ Cloud Deployment Options

### AWS Deployment

#### Using AWS ECS with Fargate

1. **Create ECR repositories**
2. **Build and push Docker images**
3. **Set up RDS PostgreSQL**
4. **Set up ElastiCache Redis**
5. **Create ECS cluster and services**
6. **Configure Application Load Balancer**
7. **Set up CloudWatch logging**

#### Using AWS EC2

1. **Launch EC2 instance (t3.medium or larger)**
2. **Follow manual deployment steps**
3. **Set up RDS and ElastiCache**
4. **Configure security groups**
5. **Set up CloudWatch monitoring**

### Google Cloud Platform

#### Using Cloud Run

1. **Build container images**
2. **Deploy to Cloud Run**
3. **Set up Cloud SQL PostgreSQL**
4. **Set up Memorystore Redis**
5. **Configure load balancer**

### DigitalOcean

#### Using App Platform

1. **Connect GitHub repository**
2. **Configure build settings**
3. **Set up managed database**
4. **Configure environment variables**

#### Using Droplets

1. **Create Ubuntu 22.04 droplet**
2. **Follow manual deployment steps**
3. **Set up managed database**
4. **Configure firewall**

### Heroku

#### Using Heroku Dynos

1. **Create Heroku app**
2. **Add PostgreSQL and Redis add-ons**
3. **Configure environment variables**
4. **Deploy via Git**

```bash
# Heroku deployment
heroku create groupgrow-mvp
heroku addons:create heroku-postgresql:hobby-dev
heroku addons:create heroku-redis:hobby-dev
heroku config:set TELEGRAM_BOT_TOKEN=your_token
git push heroku main
```

## 📊 Monitoring and Maintenance

### 1. Health Monitoring

#### System Health Checks

```bash
# Create health check script
sudo nano /usr/local/bin/groupgrow-health-check.sh
```

```bash
#!/bin/bash

# Health check script for GroupGrow
LOG_FILE="/var/log/groupgrow-health.log"
DATE=$(date '+%Y-%m-%d %H:%M:%S')

# Check API health
if curl -f http://localhost:8000/health > /dev/null 2>&1; then
    echo "$DATE - API: OK" >> $LOG_FILE
else
    echo "$DATE - API: FAILED" >> $LOG_FILE
    # Send alert (email, Slack, etc.)
fi

# Check database connection
if pg_isready -h localhost -p 5432 > /dev/null 2>&1; then
    echo "$DATE - Database: OK" >> $LOG_FILE
else
    echo "$DATE - Database: FAILED" >> $LOG_FILE
fi

# Check Redis
if redis-cli ping > /dev/null 2>&1; then
    echo "$DATE - Redis: OK" >> $LOG_FILE
else
    echo "$DATE - Redis: FAILED" >> $LOG_FILE
fi

# Check services
for service in groupgrow-backend groupgrow-bot groupgrow-celery; do
    if systemctl is-active --quiet $service; then
        echo "$DATE - $service: OK" >> $LOG_FILE
    else
        echo "$DATE - $service: FAILED" >> $LOG_FILE
    fi
done
```

```bash
# Make executable
sudo chmod +x /usr/local/bin/groupgrow-health-check.sh

# Add to crontab
sudo crontab -e
# Add: */5 * * * * /usr/local/bin/groupgrow-health-check.sh
```

### 2. Log Management

#### Centralized Logging

```bash
# Install rsyslog
sudo apt install rsyslog

# Configure log rotation
sudo nano /etc/logrotate.d/groupgrow
```

```
/var/log/groupgrow/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 groupgrow groupgrow
    postrotate
        systemctl reload groupgrow-backend
        systemctl reload groupgrow-bot
    endscript
}
```

### 3. Database Maintenance

#### Automated Backups

```bash
# Create backup script
sudo nano /usr/local/bin/groupgrow-backup.sh
```

```bash
#!/bin/bash

BACKUP_DIR="/var/backups/groupgrow"
DATE=$(date +%Y%m%d_%H%M%S)
DB_NAME="groupgrow"

# Create backup directory
mkdir -p $BACKUP_DIR

# Database backup
pg_dump $DB_NAME > $BACKUP_DIR/db_backup_$DATE.sql

# Compress backup
gzip $BACKUP_DIR/db_backup_$DATE.sql

# Remove backups older than 30 days
find $BACKUP_DIR -name "*.sql.gz" -mtime +30 -delete

# Upload to cloud storage (optional)
# aws s3 cp $BACKUP_DIR/db_backup_$DATE.sql.gz s3://your-backup-bucket/
```

```bash
# Make executable and schedule
sudo chmod +x /usr/local/bin/groupgrow-backup.sh
sudo crontab -e
# Add: 0 2 * * * /usr/local/bin/groupgrow-backup.sh
```

### 4. Performance Monitoring

#### Using Prometheus and Grafana

```yaml
# docker-compose.monitoring.yml
version: '3.8'
services:
  prometheus:
    image: prom/prometheus
    ports:
      - "9090:9090"
    volumes:
      - ./monitoring/prometheus.yml:/etc/prometheus/prometheus.yml
      
  grafana:
    image: grafana/grafana
    ports:
      - "3000:3000"
    environment:
      - GF_SECURITY_ADMIN_PASSWORD=admin
    volumes:
      - grafana_data:/var/lib/grafana

volumes:
  grafana_data:
```

### 5. Security Updates

#### Automated Security Updates

```bash
# Install unattended-upgrades
sudo apt install unattended-upgrades

# Configure automatic updates
sudo dpkg-reconfigure -plow unattended-upgrades

# Check configuration
sudo nano /etc/apt/apt.conf.d/50unattended-upgrades
```

## 🔧 Troubleshooting

### Common Issues

#### 1. Database Connection Issues

```bash
# Check PostgreSQL status
sudo systemctl status postgresql

# Check connections
sudo -u postgres psql -c "SELECT * FROM pg_stat_activity;"

# Reset connections
sudo systemctl restart postgresql
```

#### 2. Redis Connection Issues

```bash
# Check Redis status
sudo systemctl status redis-server

# Test connection
redis-cli ping

# Check memory usage
redis-cli info memory
```

#### 3. Celery Worker Issues

```bash
# Check worker status
celery -A celery_app inspect active

# Restart workers
sudo systemctl restart groupgrow-celery

# Check queue status
celery -A celery_app inspect reserved
```

#### 4. High Memory Usage

```bash
# Check memory usage
free -h
htop

# Check application memory
ps aux --sort=-%mem | head

# Restart services if needed
sudo systemctl restart groupgrow-backend
```

#### 5. SSL Certificate Issues

```bash
# Check certificate status
sudo certbot certificates

# Renew certificate
sudo certbot renew

# Test SSL configuration
openssl s_client -connect your-domain.com:443
```

### Log Analysis

#### Important Log Locations

```bash
# Application logs
tail -f /var/log/groupgrow/*.log

# System logs
journalctl -u groupgrow-backend -f
journalctl -u groupgrow-bot -f

# Nginx logs
tail -f /var/log/nginx/access.log
tail -f /var/log/nginx/error.log

# PostgreSQL logs
tail -f /var/log/postgresql/postgresql-13-main.log
```

### Performance Optimization

#### Database Optimization

```sql
-- Check slow queries
SELECT query, mean_time, calls 
FROM pg_stat_statements 
ORDER BY mean_time DESC 
LIMIT 10;

-- Analyze table statistics
ANALYZE;

-- Vacuum tables
VACUUM ANALYZE;
```

#### Redis Optimization

```bash
# Check Redis configuration
redis-cli config get "*"

# Monitor Redis performance
redis-cli --latency-history

# Check memory usage
redis-cli info memory
```

### Emergency Procedures

#### Service Recovery

```bash
# Stop all services
sudo systemctl stop groupgrow-backend
sudo systemctl stop groupgrow-bot
sudo systemctl stop groupgrow-celery
sudo systemctl stop groupgrow-celery-beat

# Check for issues
sudo systemctl status groupgrow-backend
journalctl -u groupgrow-backend --since "1 hour ago"

# Restart services
sudo systemctl start groupgrow-backend
sudo systemctl start groupgrow-bot
sudo systemctl start groupgrow-celery
sudo systemctl start groupgrow-celery-beat
```

#### Database Recovery

```bash
# Stop application services
sudo systemctl stop groupgrow-backend groupgrow-bot groupgrow-celery

# Restore from backup
gunzip -c /var/backups/groupgrow/db_backup_YYYYMMDD_HHMMSS.sql.gz | psql groupgrow

# Start services
sudo systemctl start groupgrow-backend groupgrow-bot groupgrow-celery
```

## 📞 Support

For deployment support:

1. **Check logs first** - Most issues are logged
2. **Review this guide** - Common solutions are documented
3. **Check GitHub issues** - Community solutions
4. **Contact support** - For critical production issues

---

**Happy Deploying! 🚀**

