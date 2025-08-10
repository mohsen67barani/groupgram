#!/usr/bin/env python3
"""
Database migration runner for GroupGrow MVP
"""
import asyncio
import os
import sys
from pathlib import Path
from database import DatabaseManager

async def run_migrations():
    """Run all database migrations"""
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        print("ERROR: DATABASE_URL environment variable is required")
        sys.exit(1)
    
    # Get migrations directory
    current_dir = Path(__file__).parent
    migrations_dir = current_dir.parent / "database" / "migrations"
    
    if not migrations_dir.exists():
        print(f"ERROR: Migrations directory not found: {migrations_dir}")
        sys.exit(1)
    
    print(f"Running migrations from: {migrations_dir}")
    
    db_manager = DatabaseManager(database_url)
    
    try:
        await db_manager.connect()
        await db_manager.run_migrations(str(migrations_dir))
        print("✅ All migrations completed successfully!")
    except Exception as e:
        print(f"❌ Migration failed: {str(e)}")
        sys.exit(1)
    finally:
        await db_manager.disconnect()

if __name__ == "__main__":
    asyncio.run(run_migrations())

