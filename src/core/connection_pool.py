"""
Connection Pool Manager
Manages connection pooling for databases and external APIs
Prevents resource exhaustion and improves performance
"""

import logging
from typing import Optional, Dict, Any
import aiohttp
from sqlalchemy.ext.asyncio import create_async_engine, AsyncEngine, AsyncSession
from sqlalchemy.orm import sessionmaker

logger = logging.getLogger(__name__)


class HTTPConnectionPool:
    """Manages HTTP connection pooling for external APIs"""
    
    def __init__(self, max_connections: int = 100, timeout_seconds: int = 30):
        """
        Initialize HTTP connection pool
        
        Args:
            max_connections: Maximum concurrent connections
            timeout_seconds: Request timeout
        """
        self.max_connections = max_connections
        self.timeout_seconds = timeout_seconds
        self.session: Optional[aiohttp.ClientSession] = None
        self.connector: Optional[aiohttp.TCPConnector] = None
        logger.info(f"[HTTPPool] Initialized with max_connections={max_connections}, timeout={timeout_seconds}s")
    
    async def initialize(self):
        """Initialize connection pool"""
        try:
            if self.session is not None:
                logger.info("[HTTPPool] ✅ Already initialized")
                return
            
            # Create connector with limits
            self.connector = aiohttp.TCPConnector(
                limit=self.max_connections,
                limit_per_host=self.max_connections // 10,  # 10% per host
                ttl_dns_cache=300,  # 5 minutes DNS cache
                ssl=False,  # Allow self-signed certs for development
            )
            
            # Create session with timeout
            timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
            self.session = aiohttp.ClientSession(
                connector=self.connector,
                timeout=timeout
            )
            
            logger.info("[HTTPPool] ✅ HTTP connection pool initialized")
            
        except Exception as e:
            logger.error(f"[HTTPPool] Error initializing: {e}")
            raise
    
    async def close(self):
        """Close connection pool"""
        try:
            if self.session:
                await self.session.close()
                logger.info("[HTTPPool] ✅ HTTP connection pool closed")
        except Exception as e:
            logger.error(f"[HTTPPool] Error closing: {e}")
    
    def get_session(self) -> Optional[aiohttp.ClientSession]:
        """Get session for API calls"""
        if self.session is None:
            raise RuntimeError("HTTP pool not initialized. Call initialize() first.")
        return self.session
    
    async def get(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """Make GET request using pooled connection"""
        session = self.get_session()
        return await session.get(url, **kwargs)
    
    async def post(self, url: str, **kwargs) -> aiohttp.ClientResponse:
        """Make POST request using pooled connection"""
        session = self.get_session()
        return await session.post(url, **kwargs)
    
    def get_stats(self) -> dict:
        """Get pool statistics"""
        if self.connector is None:
            return {"status": "not_initialized"}
        
        return {
            "status": "active",
            "max_connections": self.max_connections,
            "timeout_seconds": self.timeout_seconds,
            "connector_limit": self.connector._limit if self.connector else None,
            "connector_limit_per_host": self.connector._limit_per_host if self.connector else None,
        }


class DatabaseConnectionPool:
    """Manages database connection pooling"""
    
    def __init__(
        self,
        database_url: str,
        pool_size: int = 20,
        max_overflow: int = 10,
        pool_recycle: int = 3600,
        echo: bool = False
    ):
        """
        Initialize database connection pool
        
        Args:
            database_url: Database connection string
            pool_size: Number of connections to keep in pool
            max_overflow: Max overflow connections beyond pool_size
            pool_recycle: Recycle connections after N seconds (prevents stale connections)
            echo: Enable SQL logging
        """
        self.database_url = database_url
        self.pool_size = pool_size
        self.max_overflow = max_overflow
        self.pool_recycle = pool_recycle
        self.echo = echo
        self.engine: Optional[AsyncEngine] = None
        self.session_maker: Optional[sessionmaker] = None
        
        logger.info(f"[DBPool] Initialized with pool_size={pool_size}, max_overflow={max_overflow}, recycle={pool_recycle}s")
    
    async def initialize(self):
        """Initialize database engine and connection pool"""
        try:
            if self.engine is not None:
                logger.info("[DBPool] ✅ Already initialized")
                return
            
            # Create async engine with connection pooling
            self.engine = create_async_engine(
                self.database_url,
                echo=self.echo,
                pool_size=self.pool_size,
                max_overflow=self.max_overflow,
                pool_recycle=self.pool_recycle,
                pool_pre_ping=True,  # Test connection before using
                future=True,  # Use future behavior
            )
            
            # Create session factory
            self.session_maker = sessionmaker(
                self.engine,
                class_=AsyncSession,
                expire_on_commit=False,
                autocommit=False,
                autoflush=False,
            )
            
            logger.info("[DBPool] ✅ Database connection pool initialized")
            logger.info(f"[DBPool]    Pool size: {self.pool_size}")
            logger.info(f"[DBPool]    Max overflow: {self.max_overflow}")
            logger.info(f"[DBPool]    Total capacity: {self.pool_size + self.max_overflow}")
            
        except Exception as e:
            logger.error(f"[DBPool] Error initializing: {e}")
            raise
    
    async def close(self):
        """Close database engine"""
        try:
            if self.engine:
                await self.engine.dispose()
                logger.info("[DBPool] ✅ Database connection pool closed")
        except Exception as e:
            logger.error(f"[DBPool] Error closing: {e}")
    
    def get_session(self) -> AsyncSession:
        """Get database session from pool"""
        if self.session_maker is None:
            raise RuntimeError("Database pool not initialized. Call initialize() first.")
        return self.session_maker()
    
    async def execute(self, query):
        """Execute query using pooled connection"""
        async with self.get_session() as session:
            return await session.execute(query)
    
    def get_stats(self) -> dict:
        """Get pool statistics"""
        if self.engine is None:
            return {"status": "not_initialized"}
        
        try:
            pool = self.engine.pool
            return {
                "status": "active",
                "pool_size": self.pool_size,
                "max_overflow": self.max_overflow,
                "checked_out": pool.checkedout() if hasattr(pool, 'checkedout') else "unknown",
                "size": pool.size() if hasattr(pool, 'size') else "unknown",
            }
        except Exception as e:
            logger.warning(f"[DBPool] Error getting stats: {e}")
            return {"status": "error", "error": str(e)}


class ConnectionPoolManager:
    """Central manager for all connection pools"""
    
    def __init__(self):
        """Initialize connection pool manager"""
        self.http_pool: Optional[HTTPConnectionPool] = None
        self.db_pool: Optional[DatabaseConnectionPool] = None
        logger.info("[PoolManager] Initialized")
    
    async def initialize(
        self,
        database_url: Optional[str] = None,
        http_max_connections: int = 100,
        db_pool_size: int = 20
    ):
        """
        Initialize all connection pools
        
        Args:
            database_url: Database connection string (if None, skips DB pool)
            http_max_connections: Max HTTP connections
            db_pool_size: Database pool size
        """
        try:
            # Initialize HTTP pool
            self.http_pool = HTTPConnectionPool(max_connections=http_max_connections)
            await self.http_pool.initialize()
            
            # Initialize database pool if URL provided
            if database_url:
                self.db_pool = DatabaseConnectionPool(
                    database_url=database_url,
                    pool_size=db_pool_size,
                    max_overflow=db_pool_size // 2
                )
                await self.db_pool.initialize()
            
            logger.info("[PoolManager] ✅ All connection pools initialized")
            
        except Exception as e:
            logger.error(f"[PoolManager] Error initializing: {e}")
            raise
    
    async def close(self):
        """Close all connection pools"""
        try:
            if self.http_pool:
                await self.http_pool.close()
            if self.db_pool:
                await self.db_pool.close()
            
            logger.info("[PoolManager] ✅ All connection pools closed")
        except Exception as e:
            logger.error(f"[PoolManager] Error closing: {e}")
    
    def get_http_session(self) -> Optional[aiohttp.ClientSession]:
        """Get HTTP session from pool"""
        if self.http_pool is None:
            raise RuntimeError("HTTP pool not initialized")
        return self.http_pool.get_session()
    
    def get_db_session(self) -> Optional[AsyncSession]:
        """Get database session from pool"""
        if self.db_pool is None:
            raise RuntimeError("Database pool not initialized")
        return self.db_pool.get_session()
    
    def get_stats(self) -> dict:
        """Get statistics for all pools"""
        return {
            "http_pool": self.http_pool.get_stats() if self.http_pool else "not_initialized",
            "db_pool": self.db_pool.get_stats() if self.db_pool else "not_initialized",
        }


# Global instances
_http_pool: Optional[HTTPConnectionPool] = None
_db_pool: Optional[DatabaseConnectionPool] = None
_pool_manager: Optional[ConnectionPoolManager] = None


def get_http_pool() -> Optional[HTTPConnectionPool]:
    """Get global HTTP connection pool"""
    global _http_pool
    return _http_pool


def get_db_pool() -> Optional[DatabaseConnectionPool]:
    """Get global database connection pool"""
    global _db_pool
    return _db_pool


def get_connection_pool_manager() -> ConnectionPoolManager:
    """Get global connection pool manager"""
    global _pool_manager
    
    if _pool_manager is None:
        _pool_manager = ConnectionPoolManager()
    
    return _pool_manager


async def init_connection_pools(
    database_url: Optional[str] = None,
    http_max_connections: int = 100,
    db_pool_size: int = 20
) -> ConnectionPoolManager:
    """
    Initialize all connection pools
    
    Args:
        database_url: Database connection string
        http_max_connections: Max HTTP connections
        db_pool_size: Database pool size
        
    Returns:
        ConnectionPoolManager instance
    """
    global _pool_manager
    
    _pool_manager = ConnectionPoolManager()
    await _pool_manager.initialize(
        database_url=database_url,
        http_max_connections=http_max_connections,
        db_pool_size=db_pool_size
    )
    
    return _pool_manager


async def close_connection_pools():
    """Close all connection pools"""
    global _pool_manager
    
    if _pool_manager:
        await _pool_manager.close()
