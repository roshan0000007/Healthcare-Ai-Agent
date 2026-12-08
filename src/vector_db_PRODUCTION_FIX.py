"""
ChromaDB vector database integration - with telemetry disabled
"""

# ============================================================
# CRITICAL: Disable ChromaDB telemetry BEFORE any imports
# ============================================================
import os
os.environ['ANONYMIZED_TELEMETRY'] = 'false'

import chromadb
from chromadb.config import Settings
import logging

logger = logging.getLogger(__name__)

# ============================================================
# Initialize ChromaDB with telemetry disabled
# ============================================================
logger.info("[ChromaDB] 🚀 Initializing ChromaDB client...")

try:
    # Create settings with telemetry explicitly disabled
    settings = Settings(
        anonymized_telemetry=False,  # ✅ CRITICAL: Disable telemetry
        allow_reset=True,
        is_persistent=False,
        chroma_telemetry_opt_out=True  # Additional telemetry opt-out
    )
    
    # Initialize ephemeral client (in-memory, no SQLite dependency)
    chroma_client = chromadb.EphemeralClient(settings=settings)
    logger.info("[ChromaDB] ✅ Using EphemeralClient (in-memory)")
    logger.info("[ChromaDB] ✅ Telemetry disabled (ANONYMIZED_TELEMETRY=false)")
    
except Exception as e:
    logger.error(f"[ChromaDB] ❌ Failed to initialize: {e}")
    logger.error("[ChromaDB] ❌ This may be due to PostHog compatibility")
    logger.error("[ChromaDB] ❌ Verify requirements.txt has: posthog<6.0.0")
    raise

# ============================================================
# VectorDatabase class (if used by your code)
# ============================================================
class VectorDatabase:
    """Vector database interface using ChromaDB"""
    
    @staticmethod
    def initialize_collections():
        """Initialize ChromaDB collections"""
        try:
            # Create or get collections as needed
            chroma_client.get_or_create_collection(name="tests")
            chroma_client.get_or_create_collection(name="packages")
            chroma_client.get_or_create_collection(name="faqs")
            logger.info("[ChromaDB] ✅ Collections initialized")
        except Exception as e:
            logger.error(f"[ChromaDB] ❌ Failed to initialize collections: {e}")
            raise

# ============================================================
# FAQ Knowledge Base (example data)
# ============================================================
FAQ_DATA = [
    {
        'question_en': 'What is blood sugar fasting test?',
        'answer_en': 'Fasting blood sugar test measures glucose levels after 8-12 hours of fasting.',
        'category': 'tests',
    },
    {
        'question_en': 'What is the cost of full body checkup?',
        'answer_en': 'Full body checkup costs vary. Contact us for detailed package pricing.',
        'category': 'packages',
    },
]
