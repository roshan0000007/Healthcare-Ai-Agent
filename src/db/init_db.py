"""
Database Initialization
Handles database creation and table initialization
"""

import logging
from sqlalchemy import text
from src.db.schema import ALL_SCHEMAS, get_create_table_sql

logger = logging.getLogger(__name__)

def init_database(app, db):
    """
    Initialize database and create all tables
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
    """
    with app.app_context():
        try:
            # Create all tables
            db.create_all()
            logger.info("✓ All database tables created successfully")
            
            # Log table information
            for schema in ALL_SCHEMAS:
                logger.info(f"  ✓ {schema['table']}: {schema['description']}")
                
            return True
        except Exception as e:
            logger.error(f"✗ Database initialization failed: {str(e)}")
            return False

def drop_database(app, db):
    """
    Drop all tables (WARNING: Destructive operation)
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
    """
    with app.app_context():
        try:
            db.drop_all()
            logger.warning("✓ All database tables dropped")
            return True
        except Exception as e:
            logger.error(f"✗ Database drop failed: {str(e)}")
            return False

def reset_database(app, db):
    """
    Reset database (drop and recreate)
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
    """
    with app.app_context():
        try:
            drop_database(app, db)
            init_database(app, db)
            logger.info("✓ Database reset successfully")
            return True
        except Exception as e:
            logger.error(f"✗ Database reset failed: {str(e)}")
            return False

def verify_database(app, db):
    """
    Verify database integrity
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
        
    Returns:
        Dict with table count and status
    """
    with app.app_context():
        try:
            # Count tables
            result = db.session.execute(text(
                "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema=DATABASE()"
            ))
            count = result.scalar()
            
            status = {
                'connected': True,
                'table_count': count,
                'expected_tables': len(ALL_SCHEMAS),
                'status': 'healthy' if count >= len(ALL_SCHEMAS) else 'incomplete'
            }
            
            logger.info(f"Database Status: {status}")
            return status
        except Exception as e:
            logger.error(f"✗ Database verification failed: {str(e)}")
            return {
                'connected': False,
                'error': str(e)
            }

def get_table_info(app, db, table_name):
    """
    Get information about a specific table
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
        table_name: Name of the table
        
    Returns:
        Dict with table info (column count, row count, etc.)
    """
    with app.app_context():
        try:
            # Get column count
            columns = db.session.execute(text(
                f"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME='{table_name}'"
            ))
            col_count = len(list(columns))
            
            # Get row count
            rows = db.session.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
            row_count = rows.scalar()
            
            info = {
                'table': table_name,
                'columns': col_count,
                'rows': row_count,
                'status': 'healthy'
            }
            
            return info
        except Exception as e:
            logger.error(f"✗ Failed to get table info for {table_name}: {str(e)}")
            return {'table': table_name, 'error': str(e)}

def get_all_tables_info(app, db):
    """
    Get information about all tables
    
    Args:
        app: Flask application instance
        db: SQLAlchemy database instance
        
    Returns:
        Dict with info for all tables
    """
    with app.app_context():
        tables_info = {}
        for schema in ALL_SCHEMAS:
            table_name = schema['table']
            tables_info[table_name] = get_table_info(app, db, table_name)
        
        return tables_info
