#!/bin/bash

# GroupGrow MVP Setup Script
# This script sets up the development environment

set -e

echo "🚀 Setting up GroupGrow MVP..."

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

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

# Check if required tools are installed
check_requirements() {
    print_status "Checking requirements..."
    
    # Check Python
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed"
        exit 1
    fi
    
    # Check PostgreSQL
    if ! command -v psql &> /dev/null; then
        print_warning "PostgreSQL client not found. Please install PostgreSQL."
    fi
    
    # Check Redis
    if ! command -v redis-cli &> /dev/null; then
        print_warning "Redis CLI not found. Please install Redis."
    fi
    
    # Check Docker (optional)
    if command -v docker &> /dev/null; then
        print_status "Docker found - you can use Docker Compose for easy setup"
    else
        print_warning "Docker not found - manual setup required"
    fi
    
    print_status "Requirements check completed"
}

# Create virtual environment
setup_python_env() {
    print_status "Setting up Python virtual environment..."
    
    if [ ! -d "venv" ]; then
        python3 -m venv venv
        print_status "Virtual environment created"
    else
        print_status "Virtual environment already exists"
    fi
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Upgrade pip
    pip install --upgrade pip
    
    print_status "Python environment ready"
}

# Install dependencies
install_dependencies() {
    print_status "Installing dependencies..."
    
    # Backend dependencies
    if [ -f "backend/requirements.txt" ]; then
        print_status "Installing backend dependencies..."
        pip install -r backend/requirements.txt
    fi
    
    # Bot dependencies
    if [ -f "bot/requirements.txt" ]; then
        print_status "Installing bot dependencies..."
        pip install -r bot/requirements.txt
    fi
    
    print_status "Dependencies installed"
}

# Setup environment file
setup_env_file() {
    print_status "Setting up environment file..."
    
    if [ ! -f ".env" ]; then
        if [ -f ".env.example" ]; then
            cp .env.example .env
            print_status "Environment file created from example"
            print_warning "Please edit .env file with your actual configuration"
        else
            print_error ".env.example file not found"
            exit 1
        fi
    else
        print_status "Environment file already exists"
    fi
}

# Setup database
setup_database() {
    print_status "Setting up database..."
    
    # Load environment variables
    if [ -f ".env" ]; then
        export $(cat .env | grep -v '^#' | xargs)
    fi
    
    # Check if database exists
    if [ -n "$DATABASE_URL" ]; then
        print_status "Running database migrations..."
        cd backend
        python migrate.py
        cd ..
        print_status "Database setup completed"
    else
        print_warning "DATABASE_URL not set in .env file"
        print_warning "Please configure your database and run: cd backend && python migrate.py"
    fi
}

# Create necessary directories
create_directories() {
    print_status "Creating necessary directories..."
    
    mkdir -p logs
    mkdir -p uploads
    mkdir -p static
    
    print_status "Directories created"
}

# Generate JWT secret if not exists
generate_jwt_secret() {
    if [ -f ".env" ]; then
        if ! grep -q "JWT_SECRET_KEY=" .env || grep -q "JWT_SECRET_KEY=$" .env; then
            print_status "Generating JWT secret key..."
            JWT_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
            sed -i "s/JWT_SECRET_KEY=.*/JWT_SECRET_KEY=$JWT_SECRET/" .env
            print_status "JWT secret key generated"
        fi
    fi
}

# Main setup function
main() {
    echo "🎯 GroupGrow MVP Setup"
    echo "======================"
    
    check_requirements
    setup_python_env
    install_dependencies
    setup_env_file
    generate_jwt_secret
    create_directories
    setup_database
    
    echo ""
    echo "✅ Setup completed successfully!"
    echo ""
    echo "Next steps:"
    echo "1. Edit .env file with your API keys and configuration"
    echo "2. Start the services:"
    echo "   - Backend: cd backend && uvicorn main:app --reload"
    echo "   - Bot: cd bot && python main.py"
    echo "   - Celery: cd backend && celery -A celery_app worker --loglevel=info"
    echo ""
    echo "Or use Docker Compose:"
    echo "   docker-compose up -d"
    echo ""
    echo "📚 Check README.md for detailed documentation"
}

# Run main function
main "$@"

