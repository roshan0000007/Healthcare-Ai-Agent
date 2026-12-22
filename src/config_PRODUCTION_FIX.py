import os
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import URL, make_url
import logging

load_dotenv()
logger = logging.getLogger(__name__)

# ============================================================
# APPLICATION SETTINGS
# ============================================================
APP_NAME = os.getenv('APP_NAME', 'AI Agent')
APP_HOST = os.getenv('APP_HOST', '0.0.0.0')
APP_PORT = int(os.getenv('APP_PORT', 8118))
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

# ============================================================
# DATABASE CONFIGURATION
# ============================================================
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

# MySQL Alternative naming
MYSQL_HOST = os.getenv('MYSQL_HOST', DB_HOST)
MYSQL_PORT = int(os.getenv('MYSQL_PORT', DB_PORT))
MYSQL_USER = os.getenv('MYSQL_USER', DB_USER)
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', DB_PASSWORD)
MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', DB_NAME)

# ============================================================
# BUILD SQLALCHEMY DATABASE URI - FIX FOR PASSWORD MASKING
# ============================================================
# CRITICAL: Use render_as_string(hide_password=False) to preserve actual password
# DO NOT use str(db_url) which masks password as *** causing MySQL 1045 errors

def build_database_uri():
    """
    Build unmasked SQLAlchemy database URI.
    
    Handles:
    - Special characters in password (@ : / # %)
    - Double-encoding prevention
    - Fallback URI construction
    
    Returns:
        str: Unmasked database URI with actual password preserved
    """
    try:
        # Check if password is already URL-encoded (contains %XX patterns)
        is_already_encoded = '%' in MYSQL_PASSWORD and any(
            MYSQL_PASSWORD[i:i+3].startswith('%')
            for i in range(len(MYSQL_PASSWORD) - 2)
        )
        
        # If not encoded, encode now. If already encoded, use as-is to avoid double-encoding
        if not is_already_encoded:
            encoded_password = quote_plus(str(MYSQL_PASSWORD))
            logger.debug(f"[Config] Password encoded: {len(MYSQL_PASSWORD)} chars → {len(encoded_password)} chars")
        else:
            encoded_password = MYSQL_PASSWORD
            logger.debug(f"[Config] Password already encoded, using as-is")
        
        # Build URL using SQLAlchemy URL.create()
        db_url = URL.create(
            drivername='mysql+pymysql',
            username=MYSQL_USER,
            password=encoded_password,
            host=MYSQL_HOST,
            port=MYSQL_PORT,
            database=MYSQL_DATABASE,
            query={'charset': 'utf8mb4'}
        )
        
        # ✅ CRITICAL FIX: Use render_as_string(hide_password=False)
        # This preserves the actual password, unlike str(db_url) which masks it as ***
        uri = db_url.render_as_string(hide_password=False)
        
        # Verify password is preserved
        try:
            parsed = make_url(uri)
            if parsed.password == encoded_password:
                logger.debug("[Config] ✅ Password preserved in URI")
            else:
                logger.warning("[Config] ⚠️ Password mismatch after URI construction")
        except Exception as e:
            logger.warning(f"[Config] ⚠️ Could not verify URI: {e}")
        
        return uri
        
    except Exception as e:
        logger.warning(f"[Config] ⚠️ URL.create() failed: {e}, using fallback")
        
        # Fallback: Manual URI construction with explicit encoding
        try:
            is_already_encoded = '%' in MYSQL_PASSWORD
            if not is_already_encoded:
                encoded_password = quote_plus(str(MYSQL_PASSWORD))
            else:
                encoded_password = MYSQL_PASSWORD
            
            uri = f"mysql+pymysql://{MYSQL_USER}:{encoded_password}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"
            logger.info(f"[Config] Using fallback URI construction")
            return uri
        except Exception as fallback_e:
            logger.error(f"[Config] ❌ Both URL.create() and fallback failed: {fallback_e}")
            raise

# Build the final URI
SQLALCHEMY_DATABASE_URI = build_database_uri()

logger.info(f"[Config] Database URI constructed successfully")
logger.info(f"[Config]   Host: {MYSQL_HOST}:{MYSQL_PORT}")
logger.info(f"[Config]   User: {MYSQL_USER}")
logger.info(f"[Config]   Database: {MYSQL_DATABASE}")

# SQLAlchemy Settings
SQLALCHEMY_TRACK_MODIFICATIONS = False
SQLALCHEMY_ECHO = False  # ✅ Disable to prevent credential logging

# ============================================================
# REDIS CONFIGURATION
# ============================================================
REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', None)
REDIS_DB = int(os.getenv('REDIS_DB', 0))
REDIS_MAX_CONNECTIONS = int(os.getenv('REDIS_MAX_CONNECTIONS', 2000))
REDIS_SOCKET_TIMEOUT = int(os.getenv('REDIS_SOCKET_TIMEOUT', 5))

# Build Redis URL for async connections
if REDIS_PASSWORD:
    # Also check if Redis password is already encoded
    if '%' in REDIS_PASSWORD:
        redis_password = REDIS_PASSWORD
    else:
        redis_password = quote_plus(REDIS_PASSWORD)
    REDIS_URL = f"redis://:{redis_password}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
else:
    REDIS_URL = f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"

# Session configuration
SESSION_TTL_SECONDS = int(os.getenv('SESSION_TTL_SECONDS', 3600))
CALL_SESSION_TTL_SECONDS = int(os.getenv('CALL_SESSION_TTL_SECONDS', 7200))
AGENT_SESSION_TTL_SECONDS = int(os.getenv('AGENT_SESSION_TTL_SECONDS', 86400))

# ============================================================
# ASTERISK / ARI VOIP CONFIGURATION
# ============================================================
ASTERISK_IP = os.getenv('ASTERISK_IP', 'localhost')
MY_PC_IP = os.getenv('MY_PC_IP', 'localhost')
ARI_USER = os.getenv('ARI_USER', 'asterisk')
ARI_PASS = os.getenv('ARI_PASS', '')
PUBLIC_RTP_IP = os.getenv('PUBLIC_RTP_IP', '0.0.0.0')
STASIS_APP = os.getenv('STASIS_APP', 'Health_STS')
AGENT_CONTEXT = os.getenv('AGENT_CONTEXT', 'from-internal')
AGENT_EXT = os.getenv('AGENT_EXT', '100')
AGENT_PRIORITY = int(os.getenv('AGENT_PRIORITY', 1))

# ============================================================
# CALL TRANSFER CONFIGURATION
# ============================================================
TRANSFER_CONTEXT = os.getenv('TRANSFER_CONTEXT', 'from-internal')
TRANSFER_EXT = os.getenv('TRANSFER_EXT', '200')
TRANSFER_PRIORITY = int(os.getenv('TRANSFER_PRIORITY', 1))

# ============================================================
# RTP (Real-Time Transport Protocol)
# ============================================================
RTP_IP = os.getenv('RTP_IP', '0.0.0.0')
LOCAL_RTP_IP = os.getenv('LOCAL_RTP_IP', '0.0.0.0')
GREETING_RTP_WAIT_S = float(os.getenv('GREETING_RTP_WAIT_S', 2.0))
RTP_START_PORT = int(os.getenv('RTP_START_PORT', 10000))
RTP_END_PORT = int(os.getenv('RTP_END_PORT', 40000))
START_PORT = int(os.getenv('START_PORT', 10000))
END_PORT = int(os.getenv('END_PORT', 40000))
RTP_QUEUE_SIZE = int(os.getenv('RTP_QUEUE_SIZE', 2000))
UDP_RCVBUF_SIZE = int(os.getenv('UDP_RCVBUF_SIZE', 2097152))
UDP_SNDBUF_SIZE = int(os.getenv('UDP_SNDBUF_SIZE', 1048576))

# ============================================================
# AUDIO MUTING (During AI Speaking)
# ============================================================
AUDIO_MUTING_ENABLED = os.getenv('AUDIO_MUTING_ENABLED', 'true').lower() == 'true'
AUDIO_MUTING_POST_TTS_CLEAR_DELAY_MS = int(os.getenv('AUDIO_MUTING_POST_TTS_CLEAR_DELAY_MS', 200))
PREFLUSH_RX_BUFFER_STALE_FRAMES = int(os.getenv('PREFLUSH_RX_BUFFER_STALE_FRAMES', 20))

# ============================================================
# SPEECH-TO-TEXT (STT)
# ============================================================
SARVAM_API_KEY = os.getenv('SARVAM_API_KEY', '')
STT_API_KEY = os.getenv('STT_API_KEY', SARVAM_API_KEY)
SARVAM_STT_MODEL = os.getenv('SARVAM_STT_MODEL', 'saaras:v3')

# ============================================================
# NOISE CANCELLATION
# ============================================================
NOISE_CANCELLATION_ENABLED = os.getenv('NOISE_CANCELLATION_ENABLED', 'true').lower() == 'true'
NOISE_GATE_ENABLED = os.getenv('NOISE_GATE_ENABLED', 'true').lower() == 'true'
NOISE_SPECTRAL_ENABLED = os.getenv('NOISE_SPECTRAL_ENABLED', 'true').lower() == 'true'
NOISE_VAD_ENABLED = os.getenv('NOISE_VAD_ENABLED', 'true').lower() == 'true'
NOISE_FACTOR = float(os.getenv('NOISE_FACTOR', 0.8))

# Noise Gate Settings
NOISE_GATE_THRESHOLD = float(os.getenv('NOISE_GATE_THRESHOLD', 0.02))
NOISE_GATE_ATTACK_MS = float(os.getenv('NOISE_GATE_ATTACK_MS', 10))
NOISE_GATE_RELEASE_MS = float(os.getenv('NOISE_GATE_RELEASE_MS', 100))

# Spectral Subtraction Settings
SPECTRAL_FFT_SIZE = int(os.getenv('SPECTRAL_FFT_SIZE', 512))
SPECTRAL_HOP_LENGTH = int(os.getenv('SPECTRAL_HOP_LENGTH', 160))

# VAD Settings
VAD_ENERGY_THRESHOLD = float(os.getenv('VAD_ENERGY_THRESHOLD', 0.02))
VAD_ZCR_THRESHOLD = float(os.getenv('VAD_ZCR_THRESHOLD', 0.1))
VAD_FRAME_SIZE = int(os.getenv('VAD_FRAME_SIZE', 512))

# ============================================================
# LANGUAGE MODEL (LLM)
# ============================================================
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'openai')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-6-luna')
LLM_API_KEY = os.getenv('LLM_API_KEY', OPENAI_API_KEY)
LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', 1.0))  # gpt-6-luna uses default temperature
LLM_MAX_TOKENS = int(os.getenv('LLM_MAX_TOKENS', 256))

# ============================================================
# TEXT-TO-SPEECH (TTS)
# ============================================================
TTS_PROVIDER = os.getenv('TTS_PROVIDER', 'sarvam')
SARVAM_TTS_MODEL = os.getenv('SARVAM_TTS_MODEL', 'bulbul:v3')
SARVAM_TTS_SAMPLE_RATE = int(os.getenv('SARVAM_TTS_SAMPLE_RATE', 16000))
SARVAM_DEFAULT_VOICE = os.getenv('SARVAM_DEFAULT_VOICE', 'shubh')

# ============================================================
# THREAD WORKERS
# ============================================================
THREAD_POOL_SIZE = int(os.getenv('THREAD_POOL_SIZE', 250))
DB_WORKERS = int(os.getenv('DB_WORKERS', 70))

# ============================================================
# CONVERSATION HISTORY
# ============================================================
MAX_CONVERSATION_HISTORY = int(os.getenv('MAX_CONVERSATION_HISTORY', 16))

# ============================================================
# CALL LIMITS
# ============================================================
MAX_ACTIVE_CALLS = int(os.getenv('MAX_ACTIVE_CALLS', 200))
DEEPFILTERNET_ENABLED = os.getenv('DEEPFILTERNET_ENABLED', 'false').lower() == 'true'
WEBRTC_NS_ENABLED = os.getenv('WEBRTC_NS_ENABLED', 'false').lower() == 'true'

# ============================================================
# CLIENT BUSINESS INFORMATION
# ============================================================
CLIENT_BUSINESS_NAME = os.getenv('CLIENT_BUSINESS_NAME', 'Apollo Healthcare Services')
CLIENT_DEFAULT_LANGUAGE = os.getenv('CLIENT_DEFAULT_LANGUAGE', 'en')
CLIENT_GREETING = os.getenv('CLIENT_GREETING', 'Hello! Welcome to Apollo Healthcare. How can I assist you today?')
CLIENT_CLOSING_MESSAGE = os.getenv('CLIENT_CLOSING_MESSAGE', 'Thank you for your time! Our team will be in touch shortly.')

# ============================================================
# LEAD STORAGE CONFIGURATION
# ============================================================
LEAD_STORAGE_PROVIDER = os.getenv('LEAD_STORAGE_PROVIDER', 'mysql')
GOOGLE_SHEET_ID = os.getenv('GOOGLE_SHEET_ID', '')
GOOGLE_SHEET_TAB = os.getenv('GOOGLE_SHEET_TAB', 'Healthcare_Leads')
GOOGLE_APPLICATION_CREDENTIALS = os.getenv('GOOGLE_APPLICATION_CREDENTIALS', '')
EXCEL_FILE_PATH = os.getenv('EXCEL_FILE_PATH', 'data/healthcare_leads.xlsx')
EXCEL_SHEET_NAME = os.getenv('EXCEL_SHEET_NAME', 'Leads')

# ============================================================
# CHROMADB (Vector Database)
# ============================================================
CHROMADB_HOST = os.getenv('CHROMADB_HOST', 'localhost')
CHROMADB_PORT = int(os.getenv('CHROMADB_PORT', 8000))

# ============================================================
# GOOGLE SHEETS WEBHOOK
# ============================================================
GOOGLE_SHEETS_WEBHOOK_URL = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL', '')

# ============================================================
# SERVER SETTINGS
# ============================================================
PORT = int(os.getenv('PORT', APP_PORT))
CONSOLE_PORT = int(os.getenv('CONSOLE_PORT', 5001))
NODE_ENV = os.getenv('NODE_ENV', 'production')

# ============================================================
# DEMO MODE
# ============================================================
DEMO_MODE = os.getenv('DEMO_MODE', 'false').lower() == 'true'
DEMO_PATIENTS_COUNT = int(os.getenv('DEMO_PATIENTS_COUNT', 5))

# ============================================================
# TENANT CONFIGURATION
# ============================================================
TENANTS_CONFIG = {
    'apollo': {
        'name': 'Apollo Healthcare Services',
        'business_name': CLIENT_BUSINESS_NAME,
        'did': '1800-123-4567',
        'greeting_en': CLIENT_GREETING,
        'greeting_hi': 'अपोलो हेल्थकेयर सेवाओं में आपका स्वागत है। आज मैं आपकी कैसे मदद कर सकता हूँ?',
        'greeting_bn': 'Apollo Healthcare Services-এ স্বাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
        'closing_en': CLIENT_CLOSING_MESSAGE,
        'closing_hi': 'आपके समय के लिए धन्यवाद! हमारी टीम शीघ्र ही आपसे संपर्क में रहेगी।',
        'closing_bn': 'আপনার সময়ের জন্য ধন্যবাদ! আমাদের দল শীঘ্রই আপনার সাথে যোগাযোগ করবে।',
        'voice_en': SARVAM_DEFAULT_VOICE,
        'voice_hi': SARVAM_DEFAULT_VOICE,
        'voice_bn': 'nira',
        'language': CLIENT_DEFAULT_LANGUAGE,
        'stasis_app': STASIS_APP,
        'agent_ext': AGENT_EXT,
        'agent_context': AGENT_CONTEXT,
        'rtp_start_port': RTP_START_PORT,
        'rtp_end_port': RTP_END_PORT,
    },
    'suraksha': {
        'name': 'Suraksha Diagnostics',
        'business_name': CLIENT_BUSINESS_NAME,
        'did': '1800-567-8901',
        'greeting_en': 'Welcome to Suraksha Diagnostics. How may I assist you today?',
        'greeting_hi': 'सुरक्षा डायग्नोस्टिक्स में आपका स्वागत है। आज मैं आपकी कैसे मदद कर सकता हूँ?',
        'greeting_bn': 'Suraksha Diagnostics-এ স্वাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
        'closing_en': CLIENT_CLOSING_MESSAGE,
        'closing_hi': 'आपके समय के लिए धन्यवाद! हमारी टीम शीघ्र ही आपसे संपर्क में रहेगी।',
        'closing_bn': 'আপনার সময়ের জন্য ধন্যবাদ! আমাদের দल শীঘ্রই আপনার সাথে যোগাযোগ করবে।',
        'voice_en': 'veer',
        'voice_hi': 'veer',
        'voice_bn': 'neel',
        'language': CLIENT_DEFAULT_LANGUAGE,
        'stasis_app': STASIS_APP,
        'agent_ext': AGENT_EXT,
        'agent_context': AGENT_CONTEXT,
        'rtp_start_port': RTP_START_PORT,
        'rtp_end_port': RTP_END_PORT,
    }
}

# ============================================================
# SAFETY RULES
# ============================================================
SAFE_DECLINE_LINES = {
    'en': 'I cannot interpret medical results. Please consult with a doctor for proper diagnosis and advice.',
    'hi': 'मैं चिकित्सा परिणामों की व्याख्या नहीं कर सकता। उचित निदान और सलाह के लिए कृपया एक डॉक्टर से परामर्श लें।',
    'bn': 'আমি চিকিৎসা ফলাফল ব্যাখ্যা করতে পারি না। সঠিক রোগ নির্ণয় এবং পরামর্শের জন্য দয় করে একজন ডাক্তারের সাথে পরামর্শ করুন।'
}

HANDOFF_LINES = {
    'en': 'I can help with test information, booking, and packages. For other queries, let me connect you with a representative.',
    'hi': 'मैं परीक्षण जानकारी, बुकिंग और पैकेज के साथ मदद कर सकता हूँ। अन्य सवालों के लिए, मैं आपको एक प्रतिनिधि से जोड़ूंगा।',
    'bn': 'আমি পরীক্ষার তথ্য, বুকিং এবং প্যাকেজে সাহায্য করতে পারি। অন্যান্য প্রশ্নের জন্য, আমি আপনাকে একজন প্রতিনিধির সাথে সংযুক্ত করব।'
}

EMERGENCY_KEYWORDS = {
    'en': ['emergency', 'urgent', 'ambulance', 'hospital', 'sos', 'chest pain', 'difficulty breathing', 'severe bleeding'],
    'hi': ['आपातकाल', 'तुरंत', 'एम्बुलेंस', 'अस्पताल', 'सीने में दर्द', 'सांस लेने में कठिनाई'],
    'bn': ['জরুরি', 'দ্রুত', 'অ্যাম্বুলেন্স', 'হাসপাতাল', 'বুকে ব্যথা', 'শ্বাসকষ্ট'],
}

MEDICAL_ADVICE_KEYWORDS = {
    'en': ['what does', 'mean', 'medicine', 'drug', 'disease', 'diagnose', 'diagnosis', 'treatment', 'cure', 'result mean'],
    'hi': ['क्या है', 'मतलब', 'दवा', 'बीमारी', 'निदान', 'इलाज', 'परिणाम'],
    'bn': ['কি', 'অর্থ', 'ওষুধ', 'রোগ', 'রোগ নির্ণয়', 'চিকিৎসা', 'ফলাফল'],
}
