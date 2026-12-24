import os
from dotenv import load_dotenv
from urllib.parse import quote_plus
from sqlalchemy import URL
from pathlib import Path

load_dotenv()

# ============================================================
# AUDIO SAMPLE RATE CONSTANTS (Single Source of Truth)
# ============================================================
# 🔥 CRITICAL: These constants define the audio path sample rates.
# DO NOT CHANGE without understanding the full audio pipeline.
#
# RTP_SAMPLE_RATE: Asterisk ExternalMedia µ-law 8kHz
# STT_SAMPLE_RATE: Sarvam saaras:v3 accepts 16kHz
# TTS_SAMPLE_RATE: Sarvam TTS output (read from WAV header, typically 22050Hz)
#
# Every function handling PCM must declare its input rate explicitly.
# Resample exactly once at the STT input boundary (8kHz → 16kHz).

RTP_SAMPLE_RATE = 8000      # Asterisk ExternalMedia µ-law from RTP
STT_SAMPLE_RATE = 16000     # Sarvam saaras:v3 STT input
TTS_SAMPLE_RATE = 22050     # Sarvam TTS output (expected, may vary by model)

# ============================================================
# APPLICATION SETTINGS
# ============================================================
APP_NAME = os.getenv('APP_NAME', 'AI Agent')
APP_HOST = os.getenv('APP_HOST', '0.0.0.0')
APP_PORT = int(os.getenv('APP_PORT', 8118))
LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

# ============================================================
# CHROMADB CONFIGURATION - CROSS-PLATFORM (Windows & CentOS)
# ============================================================
# Use pathlib for OS-agnostic paths (works on Windows & Linux)
CHROMA_DB_PATH = Path(os.getenv('CHROMA_DB_PATH', './chroma_db')).resolve()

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
NOISE_FACTOR = float(os.getenv('NOISE_FACTOR', 0.6))  # 0.5-1.0 (FIX: Reduced from 0.95 to 0.6 to preserve speech frequencies)
# Explanation: 0.95 removes too much speech → "I didn't catch that" repeats
#             0.6 balances noise removal vs speech preservation

# Noise Gate Settings - REDUCED THRESHOLD FOR QUIET SPEAKERS
# FIX: Reduced from 0.05 to 0.01 to accept quiet but valid speech
# - Threshold 0.05 rejected ~60% of quiet speakers (false negatives)
# - Threshold 0.01 accepts quiet speakers, still filters true silence
NOISE_GATE_THRESHOLD = float(os.getenv('NOISE_GATE_THRESHOLD', 0.01))  # Reduced from 0.05
NOISE_GATE_ATTACK_MS = float(os.getenv('NOISE_GATE_ATTACK_MS', 10))    # Fast attack for clean edges
NOISE_GATE_RELEASE_MS = float(os.getenv('NOISE_GATE_RELEASE_MS', 150)) # Smooth release to avoid clicks

# Spectral Subtraction Settings
SPECTRAL_FFT_SIZE = int(os.getenv('SPECTRAL_FFT_SIZE', 512))
SPECTRAL_HOP_LENGTH = int(os.getenv('SPECTRAL_HOP_LENGTH', 160))

# VAD Settings - ULTRA-LOW FOR SENSITIVITY (Initial voice detection)
# FIX: Reduced thresholds to catch ANY voice activity (even whispers)
# Note: These are for DETECTION only, not filtering. Actual filtering happens via confidence.
VAD_ENERGY_THRESHOLD = float(os.getenv('VAD_ENERGY_THRESHOLD', 0.00001))  # Ultra-low: catch whispers
VAD_ZCR_THRESHOLD = float(os.getenv('VAD_ZCR_THRESHOLD', 0.01))         # Ultra-low: catch high-frequency speech
VAD_FRAME_SIZE = int(os.getenv('VAD_FRAME_SIZE', 512))

# ============================================================
# KRISP AI - PROFESSIONAL VOICE ISOLATION
# ============================================================
# 🎙️ Krisp removes background noise and secondary voices BEFORE VAD/STT
# - Runs in parallel with local preprocessing pipeline
# - Falls back to local pipeline if Krisp unavailable/timeout
# - Significantly improves STT accuracy in noisy environments

KRISP_ENABLED = os.getenv('KRISP_ENABLED', 'false').lower() == 'true'  # Disabled by default until API key provided
KRISP_API_KEY = os.getenv('KRISP_API_KEY', '')  # Must be set by user from https://www.krisp.ai
KRISP_MODE = os.getenv('KRISP_MODE', 'websocket')  # 'websocket' (recommended) or 'sdk'
KRISP_WS_URL = os.getenv('KRISP_WS_URL', 'wss://api.krisp.ai/v1/voice-isolation')
KRISP_TIMEOUT_MS = int(os.getenv('KRISP_TIMEOUT_MS', 250))  # 250ms typical buffer duration

# 🔥 MAXIMUM QUALITY SETTINGS FOR HEALTHCARE CALLER VOICE ISOLATION
# FIX: Set all to 'maximum' to remove ALL background noise and secondary voices
KRISP_NOISE_LEVEL = os.getenv('KRISP_NOISE_LEVEL', 'maximum')  # Aggressive: low, medium, high, MAXIMUM
KRISP_VOICE_REMOVAL_LEVEL = os.getenv('KRISP_VOICE_REMOVAL_LEVEL', 'maximum')  # Remove secondary speakers: low, medium, high, MAXIMUM
KRISP_QUALITY_MODE = os.getenv('KRISP_QUALITY_MODE', 'best')  # Highest quality: fast, balanced, BEST

KRISP_FALLBACK_STRATEGY = os.getenv('KRISP_FALLBACK_STRATEGY', 'local')  # 'local' (safe) or 'skip'
KRISP_DEBUG_LOGGING = os.getenv('KRISP_DEBUG_LOGGING', 'false').lower() == 'true'

# ============================================================
# LANGUAGE MODEL (LLM)
# ============================================================
LLM_PROVIDER = os.getenv('LLM_PROVIDER', 'openai')
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-6-luna')
LLM_API_KEY = os.getenv('LLM_API_KEY', OPENAI_API_KEY)
LLM_TEMPERATURE = float(os.getenv('LLM_TEMPERATURE', 1.0))  # gpt-6-luna uses default temperature

# 🚀 OPTIMIZED FOR REAL-TIME CALL AGENT (GPT-4o)
# Reduced from 500 to 256 tokens for faster response times
# - 256 tokens = ~170 words (sufficient for call agent responses)
# - Processing time ~300-500ms with GPT-4o (fast inference)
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
CLIENT_BUSINESS_NAME = os.getenv('CLIENT_BUSINESS_NAME', 'Apollo Clinic')
CLIENT_DEFAULT_LANGUAGE = os.getenv('CLIENT_DEFAULT_LANGUAGE', 'en')

# 🔥 Dynamic greeting with Indian IST time-based greeting
def get_time_based_greeting():
    """Generate time-based greeting in English with IST timezone"""
    from datetime import datetime
    import pytz
    
    # IST timezone (UTC+5:30)
    ist = pytz.timezone('Asia/Kolkata')
    current_time_ist = datetime.now(ist)
    hour = current_time_ist.hour
    
    # Determine greeting based on time
    if 5 <= hour < 12:
        time_greeting = "Good Morning"
    elif 12 <= hour < 17:
        time_greeting = "Good Afternoon"
    else:
        time_greeting = "Good Evening"
    
    return f"{time_greeting}! Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?"

CLIENT_GREETING = os.getenv('CLIENT_GREETING', get_time_based_greeting())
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
        # 🎙️ Apollo Clinic Standard Greeting - Warm & Professional
        'greeting': 'Thank you for contacting Apollo Clinic. My name is Sandeep Dosi, your AI Virtual Assistant. How may I assist you today with doctor appointments, diagnostic tests, or clinic services?',
        
        # Opening prompts for different customer needs
        'opening_prompts': [
            'Are you looking to book a doctor appointment or diagnostic tests?',
            'Would you like to know about our available services, or would you prefer to book an appointment?',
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
        # 🎙️ Apollo Clinic Standard Greeting - Hindi Version
        # Professional greeting adapted from English with warmth and clarity
        'greeting': 'अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?',
        'opening_prompts': [
            'क्या आप डॉक्टर से अपॉइंटमेंट बुक करना चाहते हैं या किसी जाँच के लिए?',
            'क्या आप हमारी उपलब्ध सेवाओं के बारे में जानना चाहते हैं, या आप अपॉइंटमेंट बुक करना पसंद करेंगे?',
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
        'greeting': 'নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?',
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
        'name': 'Apollo Clinic',
        'business_name': CLIENT_BUSINESS_NAME,
        'did': '1800-123-4567',
        'greeting_en': CLIENT_GREETING,
        'greeting_hi': 'अपोलो क्लिनिक में आपका स्वागत है। मेरा नाम संदीप दोसी है और मैं आपका AI वर्चुअल असिस्टेंट हूँ। आज मैं डॉक्टर अपॉइंटमेंट, जाँच (टेस्ट) या क्लिनिक से जुड़ी सेवाओं में आपकी किस प्रकार सहायता कर सकता हूँ?',
        'greeting_bn': 'নমস্কার, অ্যাপোলো ক্লিনিক-এ আপনাকে স্বাগতম। আমার নাম জনদীপ দোসি, এবং আমি আপনার AI ভার্চুয়াল অ্যাসিস্ট্যান্ট। আজ আমি ডাক্তারের অ্যাপয়েন্টমেন্ট, ডায়াগনস্টিক টেস্ট বা ক্লিনিকের অন্যান্য পরিষেবা নিয়ে আপনাকে কী ভাবে সাহায্য করতে পারি?',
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
    Language-aware silence detection thresholds
    
    Different languages have different natural pause patterns:
    - English: Faster speech, frequent short pauses (300-400ms natural)
    - Hindi: Slower pace, longer natural pauses (600-800ms common)
    - Bengali: Even slower, extended pauses between phrases
    
    These thresholds prevent cutting off speakers mid-sentence
    while still detecting end-of-utterance quickly.
    """
    
    # Silence timeout in milliseconds (when new audio arrives, timer resets)
    # OPTIMIZED FOR BACKGROUND NOISE FILTERING (FIX 3: Increased for better speaker isolation):
    # - After greeting completes, system listens with longer pauses for natural speech
    # - Increased from 350ms to 700-900ms to avoid cutting off natural pauses
    # 🔥 OPTIMIZATION FIX: Reduced to 400-600ms for FASTER name capture
    # - 700ms = ~3-4 seconds to capture name (too slow for healthcare workflow)
    # - 500ms = ~1-2 seconds to capture name (fast, still allows natural speech pauses)
    LANGUAGE_SILENCE_TIMEOUTS = {
        # 🔥 FIX: Now measured as REAL trailing silence (energy-based), not "no new RTP frames".
        # 500ms of true silence cut callers off at natural mid-sentence pauses.
        'en': 700,      # English
        'hi': 750,      # Hindi
        'bn': 750,      # Bengali
        'ta': 700,      # Tamil
        'te': 700,      # Telugu
        'kn': 750,      # Kannada
        'mr': 700,      # Marathi
        'gu': 700,      # Gujarati
        'pa': 700,      # Punjabi
    }
    
    # Minimum speech duration before considering end-of-utterance
    # OPTIMIZED FOR NOISE FILTERING (FIX: Reduced to filter out short bursts):
    # - Increased to 300ms to filter out short bursts and background audio
    # - Only valid speech (300+ ms) is processed, not noise spikes
    MIN_SPEECH_DURATION_MS = {
        'en': 300,      # English: 300ms (minimum for natural speech)
        'hi': 300,      # Hindi: 300ms
        'bn': 300,      # Bengali: 300ms
        'default': 300
    }
    
    # Maximum utterance duration (safety timeout)
    # If caller is still speaking after this, force end-of-utterance
    MAX_UTTERANCE_DURATION_MS = {
        'en': 15000,    # 15 seconds max
        'hi': 20000,    # 20 seconds max (slower pace)
        'bn': 20000,    # 20 seconds max
        'default': 15000
    }
    
    # STT Confidence threshold (reject low-confidence transcriptions)
    # FIX: Reduced from 0.75 to 0.50 for better healthcare domain support
    STT_MIN_CONFIDENCE = {
        'en': 0.50,     # English: 50% confidence (was 0.75 - too strict)
        'hi': 0.50,     # Hindi: 50% (was 0.70)
        'bn': 0.50,     # Bengali: 50% (was 0.70)
        'default': 0.50
    }
    
    # 🔥 NEW: VAD confidence threshold for utterance acceptance
    # CRITICAL FIX: Reduced from 0.60 to 0.30 to avoid rejecting natural speech
    # 0.60 = too strict, rejects many legitimate utterances
    # 0.30 = permissive, accepts speech with pauses but filters pure noise
    # This is the MINIMUM confidence needed to consider audio as "speech"
    MIN_VAD_CONFIDENCE_FOR_UTTERANCE = {
        'en': 0.30,     # 30% VAD confidence (was 0.60 - rejected normal speech)
        'hi': 0.30,     # 30% VAD confidence
        'bn': 0.30,     # 30% VAD confidence
        'default': 0.30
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


# ============================================================
# GOOGLE SHEETS INTEGRATION FOR BOOKING EXPORTS
# ============================================================
# 🔥 Webhook URL for Make.com automation to append rows to Google Sheets
# When configured, completed bookings (and partial call data on hangup)
# are automatically exported to Google Sheets with 8 required columns:
# 1. Booking Reference
# 2. Patient Name
# 3. Service Name
# 4. Total Amount (₹)
# 5. Date (DD-Mon-YYYY)
# 6. Time (HH:MM)
# 7. Collection Mode (Center/Home)
# 8. Collection Address
#
# Configuration:
# - GOOGLE_SHEETS_WEBHOOK_URL: Make.com webhook URL for appending rows
# - If not configured, exports are skipped (non-blocking, fail silently)
# - Exports happen asynchronously on background threads (non-blocking)
# - Partial data (incomplete bookings) are saved on call end with 'N/A' for missing fields
GOOGLE_SHEETS_WEBHOOK_URL = os.getenv('GOOGLE_SHEETS_WEBHOOK_URL', None)

# Google Sheets tab/collection ID for Make.com schema
GOOGLE_SHEETS_TAB = os.getenv('GOOGLE_SHEETS_TAB', 'Apollo_healthcare')

# Max retries for webhook export (exponential backoff: 1s, 2s, 4s)
GOOGLE_SHEETS_MAX_RETRIES = int(os.getenv('GOOGLE_SHEETS_MAX_RETRIES', 3))

# Export mode: 'complete_only' (default) or 'all_on_hangup'
# - 'complete_only': Only export completed bookings
# - 'all_on_hangup': Export all booking data on call hangup, even if incomplete
GOOGLE_SHEETS_EXPORT_MODE = os.getenv('GOOGLE_SHEETS_EXPORT_MODE', 'all_on_hangup')

# ============================================================
# SPARK CRM - BOOKING PUSH
# ============================================================
# Completed bookings are POSTed to the CRM (background thread, non-blocking).
# Partial/incomplete bookings are NOT pushed.
CRM_ENABLED = os.getenv('CRM_ENABLED', 'true').lower() == 'true'
# Default = Spark CRM public lead-intake endpoint, so the push works even when the server's
# .env (not in git) has no CRM_API_URL. Set CRM_API_URL in .env to override.
CRM_API_URL = os.getenv('CRM_API_URL') or \
    'https://sparkcrm.sellspark.in/api/v1/public/direct/acq_imfXQO6qBUC3GrC3rXFATyDh'
# Fixed for every booking (override in .env only if the CRM side changes them)
CRM_STATUS_ID = os.getenv('CRM_STATUS_ID') or '18747aa8-6b5f-489f-95d1-86c34e50f75f'
CRM_SOURCE_ID = os.getenv('CRM_SOURCE_ID') or '1d6aff7b-658d-49c7-bc7d-ec1c5fd86ae1'
CRM_DEFAULT_COMPANY = os.getenv('CRM_DEFAULT_COMPANY', 'Apollo Healthcare')
CRM_DEFAULT_SCORE = os.getenv('CRM_DEFAULT_SCORE', '85')
CRM_TIMEOUT_SECONDS = float(os.getenv('CRM_TIMEOUT_SECONDS', 10))
CRM_MAX_RETRIES = int(os.getenv('CRM_MAX_RETRIES', 3))

# ============================================================
# LATENCY
# ============================================================
# Extra LLM intent-routing call before every reply (~2.5-3s). Its result is not used by
# ReceptionistFlow, so it is OFF by default. Set UNIFIED_ROUTER_ENABLED=true to bring it back.
UNIFIED_ROUTER_ENABLED = os.getenv('UNIFIED_ROUTER_ENABLED', 'false').lower() == 'true'
# Krisp: after this many failures/timeouts in a row, skip Krisp for KRISP_COOLDOWN_SECONDS
# (each timeout otherwise adds KRISP_TIMEOUT_MS to every turn)
KRISP_MAX_CONSECUTIVE_FAILURES = int(os.getenv('KRISP_MAX_CONSECUTIVE_FAILURES', 2))
KRISP_COOLDOWN_SECONDS = int(os.getenv('KRISP_COOLDOWN_SECONDS', 300))
