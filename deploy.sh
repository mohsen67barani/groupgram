#!/bin/bash

# GroupGrow MVP Deployment Script
# This script handles deployment to production environment

set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
DEPLOY_ENV=${1:-production}
BACKUP_DIR="backups/$(date +%Y%m%d_%H%M%S)"

# Function to print colored output
print_status() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

print_step() {
    echo -e "${BLUE}[STEP]${NC} $1"
}

# Pre-deployment checks
pre_deployment_checks() {
    print_step "Running pre-deployment checks..."
    
    # Check if .env file exists
    if [ ! -f ".env" ]; then
        print_error ".env file not found"
        exit 1
    fi
    
    # Check if Docker is available
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed"
        exit 1
    fi
    
    # Check if docker-compose is available
    if ! command -v docker-compose &> /dev/null; then
        print_error "Docker Compose is not installed"
        exit 1
    fi
    
    # Load environment variables
    export $(cat .env | grep -v '^#' | xargs)
    
    # Check required environment variables
    required_vars=("DATABASE_URL" "TELEGRAM_BOT_TOKEN" "JWT_SECRET_KEY")
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ]; then
            print_error "Required environment variable $var is not set"
            exit 1
        fi
    done
    
    print_status "Pre-deployment checks passed"
}

# Create backup
create_backup() {
    print_step "Creating backup..."
    
    mkdir -p "$BACKUP_DIR"
    
    # Backup database
    if [ -n "$DATABASE_URL" ]; then
        print_status "Backing up database..."
        pg_dump "$DATABASE_URL" > "$BACKUP_DIR/database_backup.sql"
        print_status "Database backup created"
    fi
    
    # Backup configuration files
    cp .env "$BACKUP_DIR/"
    cp docker-compose.yml "$BACKUP_DIR/"
    
    print_status "Backup created in $BACKUP_DIR"
}

# Build and deploy containers
deploy_containers() {
    print_step "Building and deploying containers..."
    
    # Pull latest images
    print_status "Pulling latest base images..."
    docker-compose pull
    
    # Build application images
    print_status "Building application images..."
    docker-compose build --no-cache
    
    # Stop existing containers
    print_status "Stopping existing containers..."
    docker-compose down
    
    # Start new containers
    print_status "Starting new containers..."
    docker-compose up -d
    
    print_status "Containers deployed successfully"
}

# Run database migrations
run_migrations() {
    print_step "Running database migrations..."
    
    # Wait for database to be ready
    print_status "Waiting for database to be ready..."
    sleep 10
    
    # Run migrations
    docker-compose exec backend python migrate.py
    
    print_status "Database migrations completed"
}

# Health checks
health_checks() {
    print_step "Running health checks..."
    
    # Wait for services to start
    sleep 30
    
    # Check backend health
    if curl -f http://localhost:8000/health > /dev/null 2>&1; then
        print_status "Backend health check passed"
    else
        print_error "Backend health check failed"
        return 1
    fi
    
    # Check if bot is running
    if docker-compose ps bot | grep -q "Up"; then
        print_status "Bot is running"
    else
        print_error "Bot is not running"
        return 1
    fi
    
    # Check if celery worker is running
    if docker-compose ps celery_worker | grep -q "Up"; then
        print_status "Celery worker is running"
    else
        print_error "Celery worker is not running"
        return 1
    fi
    
    print_status "All health checks passed"
}

# Setup monitoring and logging
setup_monitoring() {
    print_step "Setting up monitoring and logging..."
    
    # Create log directories
    mkdir -p logs/backend logs/bot logs/celery logs/nginx
    
    # Set up log rotation (if logrotate is available)
    if command -v logrotate &> /dev/null; then
        cat > /etc/logrotate.d/groupgrow << EOF
/path/to/groupgrow/logs/*.log {
    daily
    missingok
    rotate 30
    compress
    delaycompress
    notifempty
    create 644 root root
    postrotate
        docker-compose restart nginx
    endscript
}
EOF
        print_status "Log rotation configured"
    fi
    
    print_status "Monitoring and logging setup completed"
}

# Cleanup old images and containers
cleanup() {
    print_step "Cleaning up old images and containers..."
    
    # Remove unused images
    docker image prune -f
    
    # Remove unused containers
    docker container prune -f
    
    # Remove unused volumes (be careful with this in production)
    # docker volume prune -f
    
    print_status "Cleanup completed"
}

# Rollback function
rollback() {
    print_step "Rolling back deployment..."
    
    if [ -d "$BACKUP_DIR" ]; then
        # Stop current containers
        docker-compose down
        
        # Restore configuration
        cp "$BACKUP_DIR/.env" .env
        cp "$BACKUP_DIR/docker-compose.yml" docker-compose.yml
        
        # Restore database
        if [ -f "$BACKUP_DIR/database_backup.sql" ]; then
            print_status "Restoring database..."
            psql "$DATABASE_URL" < "$BACKUP_DIR/database_backup.sql"
        fi
        
        # Start containers with old configuration
        docker-compose up -d
        
        print_status "Rollback completed"
    else
        print_error "No backup found for rollback"
        exit 1
    fi
}

# Main deployment function
deploy() {
    echo "🚀 GroupGrow MVP Deployment"
    echo "=========================="
    echo "Environment: $DEPLOY_ENV"
    echo "Timestamp: $(date)"
    echo ""
    
    pre_deployment_checks
    create_backup
    deploy_containers
    run_migrations
    
    if health_checks; then
        setup_monitoring
        cleanup
        
        echo ""
        echo "✅ Deployment completed successfully!"
        echo ""
        echo "Services:"
        echo "- Backend API: http://localhost:8000"
        echo "- Flower (Celery monitoring): http://localhost:5555"
        echo "- Database: localhost:5432"
        echo "- Redis: localhost:6379"
        echo ""
        echo "Logs:"
        echo "- View logs: docker-compose logs -f [service_name]"
        echo "- Log files: ./logs/"
        echo ""
        echo "Management:"
        echo "- Stop services: docker-compose down"
        echo "- Restart services: docker-compose restart"
        echo "- View status: docker-compose ps"
    else
        print_error "Health checks failed. Consider rolling back."
        echo "To rollback, run: $0 rollback"
        exit 1
    fi
}

# Handle different commands
case "$1" in
    "rollback")
        rollback
        ;;
    "health")
        health_checks
        ;;
    "backup")
        create_backup
        ;;
    *)
        deploy
        ;;
esac

