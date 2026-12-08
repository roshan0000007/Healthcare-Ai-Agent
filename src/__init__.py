# ============================================================
# SQLITE3 SHIM - Load pysqlite3 before ChromaDB imports
# This fixes "unsupported version of sqlite3" errors with ChromaDB
# ============================================================
import sys
try:
    import pysqlite3
    sys.modules["sqlite3"] = pysqlite3
except ImportError:
    # If pysqlite3 not installed, use system sqlite3
    pass

# Blood Test Voice Agent Backend
__version__ = "1.0.0"

