import os
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import URL

load_dotenv()

# ============================================================
# APPLICATION SETTINGS
# ============================================================
APP_NAME = os.getenv('APP_NAME', 'AI Agent')
APP_HOST = os.getenv('APP_HOST', '0.0.0.0')
APP_PORT = int(os.getenv('APP_PORT', 8118))
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

# ============================================================
# DATABASE CONFIGURATION - PASSWORD MUST BE RAW IN .ENV
# ============================================================
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', 3306))
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')  # Raw password from .env (e.g., "Seatech@123"), NOT pre-encoded
DB_NAME = os.getenv('DB_NAME', 'apolloAi')

# MySQL (Alternative naming convention)
MYSQL_HOST = os.getenv('MYSQL_HOST', DB_HOST)
MYSQL_PORT = int(os.getenv('MYSQL_PORT', DB_PORT))
MYSQL_USER = os.getenv('MYSQL_USER', DB_USER)
MYSQL_PASSWORD = os.getenv('MYSQL_PASSWORD', DB_PASSWORD)  # Raw password, NOT pre-encoded
MYSQL_DATABASE = os.getenv('MYSQL_DATABASE', DB_NAME)

# ============================================================
# BUILD SQLALCHEMY DATABASE URI WITH SAFE URL ENCODING
# ============================================================
# DB_PASSWORD is RAW in .env (e.g., Seatech@123, not Seatech%40123).
# We apply quote_plus exactly once when building the URI.
# SQLAlchemy then passes it correctly to PyMySQL.

encoded_password = quote_plus(str(MYSQL_PASSWORD))

SQLALCHEMY_DATABASE_URI = f"mysql+pymysql://{MYSQL_USER}:{encoded_password}@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DATABASE}?charset=utf8mb4"

SQLALCHEMY_TRACK_MODIFICATIONS = False
SQLALCHEMY_ECHO = False  # Disable SQL echo to prevent logging credentials

# Startup check: validate DB URI encoding
def _check_db_encoding():
    """Verify database URI encodes correctly without exposing password."""
    try:
        from sqlalchemy.engine import make_url
        url = make_url(SQLALCHEMY_DATABASE_URI)
        # If we reach here, URI is valid
        return True
    except Exception:
        return False

_DB_ENCODING_OK = _check_db_encoding()

# ============================================================
# REDIS CONFIGURATION
# ============================================================
REDIS_HOST = os.getenv('REDIS_HOST', 'localhost')
REDIS_PORT = int(os.getenv('REDIS_PORT', 6379))
REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', None)  # Raw password from .env (e.g., "Seatech@123"), NOT pre-encoded
REDIS_DB = int(os.getenv('REDIS_DB', 0))
REDIS_MAX_CONNECTIONS = int(os.getenv('REDIS_MAX_CONNECTIONS', 2000))
REDIS_SOCKET_TIMEOUT = int(os.getenv('REDIS_SOCKET_TIMEOUT', 5))

# Build Redis URL for async connections
# Password is RAW in .env (e.g., Seatech@123). We URL-encode exactly once here for the URI.
# Redis client library then passes it correctly to the server.
if REDIS_PASSWORD:
    encoded_redis_password = quote_plus(str(REDIS_PASSWORD))
    REDIS_URL = f"redis://:{encoded_redis_password}@{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"
else:
    REDIS_URL = f"redis://{REDIS_HOST}:{REDIS_PORT}/{REDIS_DB}"

# Session configuration
SESSION_TTL_SECONDS = int(os.getenv('SESSION_TTL_SECONDS', 3600))  # 1 hour default
CALL_SESSION_TTL_SECONDS = int(os.getenv('CALL_SESSION_TTL_SECONDS', 7200))  # 2 hours for calls
AGENT_SESSION_TTL_SECONDS = int(os.getenv('AGENT_SESSION_TTL_SECONDS', 86400))  # 24 hours for agents

# ============================================================
# ASTERISK / ARI VOIP CONFIGURATION
# ============================================================
ASTERISK_IP = os.getenv('ASTERISK_IP', 'localhost')
MY_PC_IP = os.getenv('MY_PC_IP', 'localhost')
ARI_USER = os.getenv('ARI_USER', 'asterisk')
ARI_PASS = os.getenv('ARI_PASS', '')

# Split ARI URLs: REST base and WebSocket separately
ARI_URL = f"http://{ASTERISK_IP}:8088"           # REST base for ARI API calls
ARI_WS_URL = f"ws://{ASTERISK_IP}:8088/ari/events"  # WebSocket for event stream

# ARI HTTP timeout and reconnection settings
ARI_HTTP_TIMEOUT_S = int(os.getenv('ARI_HTTP_TIMEOUT_S', 5))  # 5 second timeout for ARI REST calls
ARI_CONNECT_RETRY_MAX_S = int(os.getenv('ARI_CONNECT_RETRY_MAX_S', 30))  # Max 30s for reconnection attempts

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
# 🔊 Advanced noise cancellation for caller voice isolation
NOISE_CANCELLATION_ENABLED = os.getenv('NOISE_CANCELLATION_ENABLED', 'true').lower() == 'true'
NOISE_GATE_ENABLED = os.getenv('NOISE_GATE_ENABLED', 'true').lower() == 'true'
NOISE_SPECTRAL_ENABLED = os.getenv('NOISE_SPECTRAL_ENABLED', 'true').lower() == 'true'
NOISE_VAD_ENABLED = os.getenv('NOISE_VAD_ENABLED', 'true').lower() == 'true'
NOISE_FACTOR = float(os.getenv('NOISE_FACTOR', 0.8))  # 0.5-1.0 (higher = more aggressive)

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
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'groq')
GROQ_API_KEY = os.getenv('GROQ_API_KEY', '')
GROQ_MODEL = os.getenv('GROQ_MODEL', 'openai/gpt-oss-20b')
LLM_API_KEY = os.getenv('LLM_API_KEY', GROQ_API_KEY)
LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', 0.3))

# 🚀 OPTIMIZED FOR REAL-TIME CALL AGENT (openai/gpt-oss-20b)
# Reduced from 500 to 256 tokens for faster response times
# - 256 tokens = ~170 words (sufficient for call agent responses)
# - Processing time ~400-600ms with Groq (vs 800ms-1s+ with 500 tokens)
# - Prevents long-winded responses that exceed customer attention span
LLM_MAX_TOKENS = int(os.getenv('LLM_MAX_TOKENS', 256))

# ============================================================
# TEXT-TO-SPEECH (TTS)
# ============================================================
TTS_PROVIDER = os.getenv('TTS_PROVIDER', 'sarvam')
SARVAM_TTS_MODEL = os.getenv('SARVAM_TTS_MODEL', 'bulbul:v3')
# Sarvam bulbul:v3 supports 16000 Hz (confirmed from docs)
# Keep at 16000; single resampler in audio pipeline handles conversion to 8000
SARVAM_TTS_SAMPLE_RATE = int(os.getenv('SARVAM_TTS_SAMPLE_RATE', 8000))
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
# 🎙️ RECEPTIONIST CONVERSATION FLOW (Zero-Delay, Smooth)
# ============================================================
# Professional healthcare receptionist dialogue with:
# - Natural pauses for listening
# - Smooth transitions between topics
# - Warm, friendly tone in female voice (shubh)
# - No awkward silence or delays
# - Progressive information gathering
# ============================================================

import os

RECEPTIONIST_FLOW = {
    'en': {
        # Initial greeting (plays automatically after DTMF language selection)
        'greeting': 'Hello! Welcome to Apollo Healthcare. I\'m shubh, your healthcare assistant. How can I help you today?',
        
        # Opening prompts for different customer needs
        'opening_prompts': [
            'Are you looking to book a health checkup, or do you have questions about our wellness packages?',
            'Would you like to know about our available test packages, or would you prefer to book an appointment?',
        ],
        
        # Test/Package Discovery
        'package_inquiry': {
            'intro': 'Great! We have comprehensive health packages tailored to your needs.',
            'options': 'Would you like to hear about our basic wellness package, advanced health checkup, or preventive screening packages?',
            'clarify': 'Could you tell me what specific health concerns you\'d like to address?',
        },
        
        # Mobile Number Collection (smooth & natural)
        'mobile_collection': {
            'intro': 'Perfect! To help you better and send confirmation details, may I have your mobile number please?',
            'validation': 'Thank you! I have your number as {phone_number}. Is that correct?',
            'correction': 'Could you please repeat that number for me?',
            'confirm': 'Great! I\'ve noted your number {phone_number}.',
        },
        
        # Name Collection (warm greeting)
        'name_collection': {
            'intro': 'And what\'s your name, please?',
            'confirm': 'Wonderful to meet you, {name}!',
        },
        
        # Health History (empathetic approach)
        'health_history': {
            'intro': 'To recommend the right package, could you share any existing health conditions or concerns?',
            'options': 'For example, do you have diabetes, hypertension, heart concerns, or just looking for preventive care?',
            'flexible': 'No worries! Our preventive packages work great for general wellness.',
        },
        
        # Age/Demographic Info (casual, non-intrusive)
        'demographic': {
            'intro': 'Roughly which age group are you in? This helps us tailor the package.',
            'options': 'Under 30, 30-45, 45-60, or above 60?',
        },
        
        # Preferred Test Center (location-based)
        'location': {
            'intro': 'Which city or area are you located in?',
            'options': 'We have centers in Mumbai, Bangalore, Delhi, Hyderabad, and Chennai.',
            'nearest': 'Your nearest center is at {location}. Does that work for you?',
        },
        
        # Appointment Scheduling
        'scheduling': {
            'intro': 'Excellent! When would be convenient for you?',
            'availability': 'We have morning slots from 7 AM to noon, and afternoon slots from 2 PM to 6 PM.',
            'days': 'Which day works best for you? We\'re available Monday through Sunday.',
            'confirm_time': 'Perfect! I have you scheduled for {date} at {time}. ',
        },
        
        # Booking Confirmation (reassuring)
        'booking_confirmation': {
            'summary': 'Let me confirm your booking details:',
            'details': 'Name: {name}, Package: {package}, Date: {date}, Time: {time}, Center: {location}, Contact: {phone}',
            'confirmation': 'You\'ll receive a confirmation SMS and email shortly with all the details and preparation instructions.',
            'final_message': 'Thank you for choosing Apollo Healthcare! We look forward to serving you. Take care!',
        },
        
        # Follow-up options
        'followup': {
            'prompt': 'Is there anything else I can help you with today?',
            'faq': 'You can also ask me about test preparations, pricing, or our special packages.',
        },
        
        # Natural transitions (no awkward pauses)
        'transitions': {
            'thinking': 'Let me get that information for you...',
            'processing': 'One moment please...',
            'understanding': 'I understand, let me note that down.',
            'connecting': 'Connecting you with our specialist now...',
        },
        
        # Affirmations (builds confidence)
        'affirmations': [
            'That\'s great!',
            'Wonderful choice!',
            'Perfect!',
            'Sounds good!',
            'Got it!',
            'Absolutely!',
            'Excellent!',
        ],
        
        # Closing messages
        'closing': {
            'thank_you': 'Thank you so much for your time today!',
            'confirmation': 'Your booking is confirmed and details are on the way.',
            'followup_message': 'Our team will give you a call 24 hours before your appointment to remind you.',
            'preparation': 'Please check your email for fasting and preparation instructions if applicable.',
            'final': 'Have a great day, and see you soon at Apollo Healthcare!',
        },
        
        # Error handling (graceful)
        'errors': {
            'not_understood': 'I didn\'t quite catch that. Could you please repeat?',
            'invalid_phone': 'That doesn\'t seem like a valid number. Could you please repeat your 10-digit number?',
            'no_availability': 'Unfortunately, we don\'t have availability at that time. Would another time work?',
            'repeat_request': 'Let me try that again. Could you please provide...',
        },
    },
    
    'hi': {
        # 🔥 FIX: Use CLIENT_GREETING from .env translated to Hindi
        'greeting': 'नमस्ते! अपोलो हेल्थकेयर में आपका स्वागत है। मैं आपको हमारे स्वास्थ्य पैकेजों को समझने और आपकी वेलनेस चेकअप बुक करने में मदद करने के लिए यहां हूं। मैं आपकी कैसे मदद कर सकता हूं?',
        'opening_prompts': [
            'क्या आप एक स्वास्थ्य जाँच बुक करना चाहते हैं, या आपको हमारे वेलनेस पैकेजों के बारे में सवाल हैं?',
            'क्या आप हमारे उपलब्ध टेस्ट पैकेजों के बारे में जानना चाहते हैं, या आप एक अपॉइंटमेंट बुक करना पसंद करेंगे?',
        ],
        'package_inquiry': {
            'intro': 'शानदार! हमारे पास आपकी जरूरतों के अनुसार व्यापक स्वास्थ्य पैकेज हैं।',
            'options': 'क्या आप हमारे बेसिक वेलनेस पैकेज, एडवांस्ड हेल्थ चेकअप, या प्रिवेंटिव स्क्रीनिंग पैकेजों के बारे में सुनना चाहते हैं?',
        },
        'mobile_collection': {
            'intro': 'बहुत अच्छा! आपको बेहतर सेवा देने और पुष्टि विवरण भेजने के लिए, क्या मैं आपका मोबाइल नंबर ले सकती हूँ?',
            'validation': 'धन्यवाद! मेरे पास आपका नंबर {phone_number} है। क्या यह सही है?',
            'confirm': 'बहुत अच्छा! मैंने आपका नंबर {phone_number} नोट कर लिया है।',
        },
        'name_collection': {
            'intro': 'और आपका नाम क्या है, कृपया?',
            'confirm': 'आपसे मिलकर बहुत खुशी हुई, {name}!',
        },
        'booking_confirmation': {
            'summary': 'आपकी बुकिंग की जानकारी की पुष्टि करने दीजिए:',
            'details': 'नाम: {name}, पैकेज: {package}, तारीख: {date}, समय: {time}',
            'confirmation': 'आपको शीघ्र ही एक पुष्टि एसएमएस और ईमेल मिलेगा।',
            'final_message': 'अपोलो हेल्थकेयर चुनने के लिए धन्यवाद! हम आपकी सेवा के लिए उत्सुक हैं।',
        },
        'affirmations': [
            'यह बहुत अच्छा है!',
            'शानदार पसंद!',
            'बिल्कुल सही!',
            'बहुत अच्छा!',
            'समझ गई!',
        ],
    },
    
    'bn': {
        # 🔥 FIX: Use CLIENT_GREETING from .env translated to Bengali
        'greeting': 'স্বাগতম অ্যাপোলো হেলথকেয়ারে। আমি আপনাকে আমাদের স্বাস্থ্য প্যাকেজগুলি বুঝতে এবং আপনার ওয়েলনেস চেকআপ বুক করতে সাহায্য করতে এখানে আছি। আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
        'opening_prompts': [
            'আপনি কি স্বাস্থ্য পরীক্ষা বুক করতে চান বা আমাদের ওয়েলনেস প্যাকেজ সম্পর্কে প্রশ্ন রয়েছে?',
            'আপনি কি আমাদের উপলब্ধ পরীক্ষা প্যাকেজ সম্পর্কে জানতে চান বা অ্যাপয়েন্টমেন্ট বুক করতে পছন্দ করেন?',
        ],
        'package_inquiry': {
            'intro': 'দুর্দান্ত! আমাদের কাছে আপনার চাহিদা অনুযায়ী ব্যাপক স্বাস্থ্য প্যাকেজ রয়েছে।',
            'options': 'আপনি কি আমাদের বেসিক ওয়েলনেস প্যাকেজ, অ্যাডভান্সড হেলথ চেকআপ বা প্রিভেন্টিভ স্ক্রীনিং প্যাকেজ সম্পর্কে শুনতে চাইবেন?',
        },
        'mobile_collection': {
            'intro': 'নিখুঁত! আপনাকে ভালোভাবে সেবা দিতে এবং নিশ্চিতকরণ বিবরণ পাঠাতে, আপনার মোবাইল নম্বর দিতে পারেন?',
            'validation': 'ধন্যবাদ! আমার কাছে আপনার নম্বর {phone_number}। এটি সঠিক?',
            'confirm': 'দুর্দান্ত! আমি আপনার নম্বর {phone_number} নোট করেছি।',
        },
        'affirmations': [
            'এটি দুর্দান্ত!',
            'অসাধারণ পছন্দ!',
            'নিখুঁত!',
            'খুবই ভালো!',
            'বুঝেছি!',
        ],
    }
}

# ============================================================
# 🎵 TTS VOICE SETTINGS FOR FEMALE RECEPTIONIST
# ============================================================
# Configured for Sarvam AI "shubh" - warm, professional female voice
RECEPTIONIST_VOICE = {
    'en': {
        'voice': 'shubh',      # Warm, friendly female voice
        'pitch': 0.1,          # Slight pitch up for friendliness (-0.5 to 0.5)
        'pace': 0.9,           # Natural speech speed (0.5-2.0, 0.9 = natural)
        'loudness': 1.0,       # Normal volume (0.1-2.5)
        'emotion': 'warm',     # Emotional tone
    },
    'hi': {
        'voice': 'shubh',      # Same warm voice in Hindi
        'pitch': 0.1,
        'pace': 0.9,
        'loudness': 1.0,
        'emotion': 'warm',
    },
    'bn': {
        'voice': 'nira',       # Bengali-optimized female voice
        'pitch': 0.1,
        'pace': 0.9,
        'loudness': 1.0,
        'emotion': 'warm',
    }
}

# ============================================================
# ⏱️ TIMING CONFIGURATION (Zero-Delay Smooth Flow)
# ============================================================
# These timings ensure no awkward silence and smooth transitions
CONVERSATION_TIMINGS = {
    'greeting_to_opening': 1.5,        # 1.5s pause after greeting for listening
    'between_prompts': 0.8,            # 0.8s natural pause between questions
    'thinking_pause': 0.4,             # Quick thinking pause
    'confirmation_delay': 0.5,         # Brief pause before confirmation
    'transition_pause': 0.6,           # Natural transition pause
    'listening_window_ms': 15000,      # 15s timeout for customer response
    'tts_synthesis_max_ms': 2000,      # Max 2s for TTS synthesis (pre-cached if possible)
}

# ============================================================
# 📋 CONVERSATION STATE MACHINE
# ============================================================
# Tracks customer journey without delays
CONVERSATION_STATES = {
    'START': 'Initial greeting - waiting for customer response',
    'INQUIRY_TYPE': 'Determine if booking, information, or general query',
    'PACKAGE_SELECTION': 'Help customer choose right health package',
    'PERSONAL_INFO': 'Collect name, age, health history',
    'CONTACT_INFO': 'Collect mobile number and email',
    'LOCATION_PREFERENCE': 'Identify preferred test center',
    'APPOINTMENT_BOOKING': 'Schedule date and time',
    'CONFIRMATION': 'Confirm all details and send booking',
    'FOLLOWUP': 'Offer additional help or close call',
    'TRANSFER': 'Transfer to human agent if needed',
    'CLOSING': 'Thank you and goodbye',
}

# ============================================================
# 🎯 QUICK RESPONSE LIBRARY (Pre-cached for zero-delay)
# ============================================================
# Short, natural responses that play instantly
QUICK_RESPONSES = {
    'en': {
        'acknowledge': [
            'Got it!',
            'Understood!',
            'Noted!',
            'Perfect!',
            'Thanks!',
            'Great!',
        ],
        'transition': [
            'Let me help with that...',
            'I\'ll get that for you...',
            'One moment...',
            'Let me check...',
            'Absolutely!',
            'Of course!',
        ],
        'confirmation': [
            'So I have that as...',
            'Just to confirm...',
            'That\'s {info}, correct?',
            'You mentioned...',
            'If I understood correctly...',
        ],
    },
    'hi': {
        'acknowledge': [
            'समझ गई!',
            'ठीक है!',
            'बिल्कुल!',
            'शुक्रिया!',
            'बहुत अच्छा!',
        ],
        'transition': [
            'मैं मदद करती हूँ...',
            'एक पल...',
            'मैं जाँच करती हूँ...',
            'बिल्कुल!',
            'निश्चित!',
        ],
    },
    'bn': {
        'acknowledge': [
            'বুঝেছি!',
            'ঠিক আছে!',
            'নিখুঁত!',
            'ধন্যবাদ!',
            'দুর্দান্ত!',
        ],
        'transition': [
            'আমি সাহায্য করছি...',
            'এক মুহূর্ত...',
            'আমি চেক করছি...',
            'অবশ্যই!',
        ],
    }
}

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
# Webhook URL for appending call data to Google Sheets
GOOGLE_SHEETS_WEBHOOK_URL = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL', '')

# ============================================================
# SERVER SETTINGS
# ============================================================
PORT = int(os.getenv('PORT', APP_PORT))
CONSOLE_PORT = int(os.getenv('CONSOLE_PORT', 5001))
NODE_ENV = os.getenv('NODE_ENV', 'production')

# ============================================================
# RTP PROTOCOL CONSTANTS
# ============================================================
import struct

# RTP frame size for ULAW codec (20ms at 8kHz = 160 samples per frame)
RTP_FRAME_SIZE = 160

# RTP header format (packed binary struct)
RTP_HDR_FMT = struct.Struct('>BBHii')  # Fixed header format for RTP

# Audio sample rate (8000 Hz for ULAW/PCMU - Asterisk standard)
RTP_SAMPLE_RATE = 8000

# ULAW comfort noise frame (all 0xFF for silence in ULAW)
RTP_COMFORT_NOISE_ULAW = b'\xff' * RTP_FRAME_SIZE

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
        'closing_bn': 'আপনার সময়ের জন্য ধন্যবাদ! আমাদের দল শীঘ्रই আপনার সাথে যোগাযোগ করবে।',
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
        'greeting_bn': 'Suraksha Diagnostics-এ স্বাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
        'closing_en': CLIENT_CLOSING_MESSAGE,
        'closing_hi': 'आपके समय के लिए धन्यवाद! हमारी टीम शीघ्र ही आपसे संपर्क में रहेगी।',
        'closing_bn': 'আপনার সময়ের জন্য ধন্যবাদ! আমাদের দল শীঘ्রই আপনার সাথে যোগাযোগ করবে।',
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

# ============================================================
# MEDICAL ADVICE KEYWORDS
# ============================================================
MEDICAL_ADVICE_KEYWORDS = {
    'en': ['what does', 'mean', 'medicine', 'drug', 'disease', 'diagnose', 'diagnosis', 'treatment', 'cure', 'result mean'],
    'hi': ['क्या है', 'मतलब', 'दवा', 'बीमारी', 'निदान', 'इलाज', 'परिणाम'],
    'bn': ['কি', 'অর্থ', 'ওষুধ', 'রোগ', 'রোগ নির্ণয়', 'চিকিৎসা', 'ফলাফল'],
}


# ============================================================
# SPEECH DETECTION & CONVERSATION TIMEOUTS (LANGUAGE-AWARE)
# ============================================================

class SilenceDetectionConfig:
    """
    Language-aware silence detection thresholds for healthcare queries
    
    🔥 FIX #3: Optimized for healthcare domain where patients:
    - Explain symptoms in complete thoughts (longer utterances)
    - Take time to formulate responses (longer pauses within utterance)
    - May have natural speech patterns with extended hesitation
    
    Different languages have different natural pause patterns:
    - English: Faster speech, but medical terms slow delivery (500-800ms pauses ok)
    - Hindi: Slower pace, longer natural pauses (700-1000ms between clauses)
    - Bengali: Even slower, extended pauses between phrases (800-1200ms)
    
    These thresholds prevent cutting off speakers mid-sentence
    while still detecting end-of-utterance quickly.
    """
    
    # Silence timeout in milliseconds (when new audio arrives, timer resets)
    # 🔥 FIX #3: Increased from 450ms to 800ms for healthcare queries
    # - Healthcare queries often include explanations with natural pauses
    # - Examples: "I have [pause] high blood pressure [pause] for two months"
    # - 800ms allows for natural thinking time without cutting off mid-sentence
    # Increase these if speakers are cut off mid-sentence
    # Decrease for faster utterance completion
    LANGUAGE_SILENCE_TIMEOUTS = {
        'en': 800,      # 🔥 UPDATED: English healthcare: 800ms (was 450ms)
        'hi': 1000,     # 🔥 UPDATED: Hindi: 1000ms (was 700ms) - slower delivery
        'bn': 1200,     # 🔥 UPDATED: Bengali: 1200ms (was 750ms) - slowest
        'ta': 1000,     # Tamil: 1000ms (similar to Hindi)
        'te': 1000,     # Telugu: 1000ms (similar to Hindi)
        'kn': 1200,     # Kannada: 1200ms (similar to Bengali)
        'mr': 900,      # Marathi: 900ms (between English and Hindi)
        'gu': 1000,     # Gujarati: 1000ms (similar to Hindi)
        'pa': 1000,     # Punjabi: 1000ms (similar to Hindi)
    }
    
    # Minimum speech duration before considering end-of-utterance
    # Prevents single word bursts or noise from being treated as valid utterances
    # 🔥 FIX #3: Reduced from 200ms to 150ms to accept short acknowledgments
    # - "हाँ" (yes) = ~100ms
    # - "जी" (yes) = ~100ms
    # - "नहीं" (no) = ~150ms
    # - "Yes" = ~80ms
    # - "No" = ~100ms
    # - "Okay" = ~200ms
    MIN_SPEECH_DURATION_MS = {
        'en': 150,      # 🔥 UPDATED: Reduced from 200ms to catch "Yes"/"No" (was 200ms)
        'hi': 150,      # 🔥 UPDATED: Reduced from 250ms to catch "हाँ"/"जी" (was 250ms)
        'bn': 150,      # 🔥 UPDATED: Reduced to catch short Bengali responses
        'default': 150
    }
    
    # Maximum utterance duration (safety timeout)
    # If caller is still speaking after this, force end-of-utterance
    # 🔥 FIX #3: Increased from 15s/20s to 30s for detailed medical histories
    # - Patient may explain full medical history (20-30 seconds normal)
    MAX_UTTERANCE_DURATION_MS = {
        'en': 30000,    # 🔥 UPDATED: Increased from 15s to 30s (detailed queries)
        'hi': 35000,    # 🔥 UPDATED: Increased from 20s to 35s (slower pace)
        'bn': 35000,    # 🔥 UPDATED: Increased from 20s to 35s
        'default': 30000
    }
    
    # STT Confidence threshold (reject low-confidence transcriptions)
    # 🔥 FIX #3: Reduced to accept accented/quiet speech better
    # - Legitimate medical queries may have accent (non-native speakers)
    # - Quiet callers still need to be understood
    # Set higher to be more strict about background noise
    # Set lower to accept more partial/uncertain matches
    STT_MIN_CONFIDENCE = {
        'en': 0.65,     # 🔥 UPDATED: Reduced from 0.75 to 0.65 (accept more variants)
        'hi': 0.60,     # 🔥 UPDATED: Reduced from 0.70 to 0.60 (complex phonetics)
        'bn': 0.60,     # 🔥 UPDATED: Reduced to 0.60
        'default': 0.65
    }
    
    @staticmethod
    def get_silence_timeout(language: str = 'en') -> int:
        """Get silence timeout for language"""
        return SilenceDetectionConfig.LANGUAGE_SILENCE_TIMEOUTS.get(
            language,
            SilenceDetectionConfig.LANGUAGE_SILENCE_TIMEOUTS.get('en')
        )
    
    @staticmethod
    def get_min_speech_duration(language: str = 'en') -> int:
        """Get minimum speech duration for language"""
        return SilenceDetectionConfig.MIN_SPEECH_DURATION_MS.get(
            language,
            SilenceDetectionConfig.MIN_SPEECH_DURATION_MS.get('default')
        )
    
    @staticmethod
    def get_max_utterance_duration(language: str = 'en') -> int:
        """Get maximum utterance duration for language"""
        return SilenceDetectionConfig.MAX_UTTERANCE_DURATION_MS.get(
            language,
            SilenceDetectionConfig.MAX_UTTERANCE_DURATION_MS.get('default')
        )
    
    @staticmethod
    def get_stt_confidence_threshold(language: str = 'en') -> float:
        """Get STT confidence threshold for language"""
        return SilenceDetectionConfig.STT_MIN_CONFIDENCE.get(
            language,
            SilenceDetectionConfig.STT_MIN_CONFIDENCE.get('default')
        )
