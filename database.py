"""
Database connection and utilities for GroupGrow MVP
"""
import os
import asyncio
from typing import Optional
import asyncpg
from databases import Database
import logging

logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self, database_url: str):
        self.database_url = database_url
        self.database = Database(database_url)
        self._pool: Optional[asyncpg.Pool] = None
    
    async def connect(self):
        """Connect to the database"""
        await self.database.connect()
        self._pool = await asyncpg.create_pool(self.database_url)
        logger.info("Database connected successfully")
    
    async def disconnect(self):
        """Disconnect from the database"""
        if self._pool:
            await self._pool.close()
        await self.database.disconnect()
        logger.info("Database disconnected")
    
    async def execute_migration(self, migration_file: str):
        """Execute a SQL migration file"""
        try:
            with open(migration_file, 'r') as f:
                sql_content = f.read()
            
            # Split by semicolon and execute each statement
            statements = [stmt.strip() for stmt in sql_content.split(';') if stmt.strip()]
            
            async with self._pool.acquire() as conn:
                async with conn.transaction():
                    for statement in statements:
                        if statement:
                            await conn.execute(statement)
            
            logger.info(f"Migration {migration_file} executed successfully")
            return True
        except Exception as e:
            logger.error(f"Migration {migration_file} failed: {str(e)}")
            return False
    
    async def run_migrations(self, migrations_dir: str):
        """Run all migration files in order"""
        import glob
        migration_files = sorted(glob.glob(f"{migrations_dir}/*.sql"))
        
        for migration_file in migration_files:
            success = await self.execute_migration(migration_file)
            if not success:
                raise Exception(f"Migration failed: {migration_file}")
        
        logger.info("All migrations completed successfully")
    
    async def get_user_coin_balance(self, user_id: int) -> int:
        """Get user's current coin balance using the ledger function"""
        query = "SELECT get_user_coin_balance($1)"
        result = await self.database.fetch_val(query, user_id)
        return result or 0
    
    async def create_transaction(self, user_id: int, transaction_type: str, 
                               amount: int, reference_id: Optional[int] = None,
                               reference_type: Optional[str] = None,
                               description: Optional[str] = None) -> int:
        """Create a new transaction record"""
        query = """
        INSERT INTO transactions (user_id, transaction_type, amount, reference_id, reference_type, description)
        VALUES ($1, $2, $3, $4, $5, $6)
        RETURNING id
        """
        transaction_id = await self.database.fetch_val(
            query, user_id, transaction_type, amount, reference_id, reference_type, description
        )
        return transaction_id

# Global database instance
db_manager: Optional[DatabaseManager] = None

def get_database() -> DatabaseManager:
    """Get the global database manager instance"""
    global db_manager
    if db_manager is None:
        database_url = os.getenv("DATABASE_URL")
        if not database_url:
            raise ValueError("DATABASE_URL environment variable is required")
        db_manager = DatabaseManager(database_url)
    return db_manager

async def init_database():
    """Initialize database connection"""
    db = get_database()
    await db.connect()
    return db

async def close_database():
    """Close database connection"""
    global db_manager
    if db_manager:
        await db_manager.disconnect()
        db_manager = None

