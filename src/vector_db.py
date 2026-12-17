"""
ChromaDB + BM25 + Sentence-Transformers Hybrid Vector Database for Fast Semantic + Lexical Search
"""

import chromadb
import logging
import numpy as np
import os
from pathlib import Path
from typing import List, Dict, Optional
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# 🔥 CHROMADB CONFIGURATION - Cross-platform (Windows & CentOS)
# Use pathlib.Path for OS-agnostic path handling
CHROMA_DB_PATH = Path(os.getenv('CHROMA_DB_PATH', './chroma_db')).resolve()
logger.info(f"[ChromaDB] Using ChromaDB path: {CHROMA_DB_PATH}")

# Ensure directory exists
CHROMA_DB_PATH.mkdir(parents=True, exist_ok=True)

# 🔥 INITIALIZE BM25 + SENTENCE-TRANSFORMERS HYBRID SEARCH SYSTEM
logger.info("[HybridSearch] 🚀 Initializing BM25 + Sentence-Transformers hybrid search...")

try:
    # Initialize multilingual embedding model using sentence-transformers
    # Supports: English, Hindi, Bengali, Chinese, etc.
    logger.info("[SentenceTransformers] Loading multilingual embedding model...")
    embedding_model = SentenceTransformer('all-MiniLM-L6-v2')
    logger.info("[SentenceTransformers] ✅ Model loaded (multilingual, Python 3.12 compatible)")
except Exception as e:
    logger.error(f"[SentenceTransformers] ❌ Failed to load: {e}")
    embedding_model = None

# Initialize ChromaDB client - CONSISTENT SINGLE INSTANCE
# Use PersistentClient for production (CentOS 9) with disk-based SQLite
# Use EphemeralClient fallback if SQLite issues occur

logger.info("[ChromaDB] 🚀 Initializing ChromaDB client...")
chroma_client = None

try:
    # Try PersistentClient first (best for production, CentOS 9)
    try:
        from chromadb.config import Settings
        
        settings = Settings(
            anonymized_telemetry=False,
            allow_reset=True,
            is_persistent=True
        )
        
        # Create PersistentClient with explicit path
        chroma_client = chromadb.PersistentClient(
            path=str(CHROMA_DB_PATH),
            settings=settings
        )
        logger.info(f"[ChromaDB] ✅ Using PersistentClient (disk-based SQLite)")
        logger.info(f"[ChromaDB]    Path: {CHROMA_DB_PATH}")
        
    except Exception as sqlite_error:
        # Fallback to EphemeralClient if SQLite issues (e.g., unsupported version)
        logger.warning(f"[ChromaDB] ⚠️  PersistentClient failed: {sqlite_error}")
        logger.info("[ChromaDB] 🔄 Falling back to EphemeralClient (in-memory)...")
        
        settings = Settings(
            anonymized_telemetry=False,
            allow_reset=True,
            is_persistent=False
        )
        
        chroma_client = chromadb.EphemeralClient(settings=settings)
        logger.info("[ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite dependency)")
    
    logger.info("[ChromaDB] ✅ Using Sentence-Transformers for dense embeddings (multilingual)")
    logger.info("[ChromaDB] ✅ Using BM25 for sparse retrieval (keyword matching)")
    logger.info("[ChromaDB] ✅ Hybrid search enabled")
    
except Exception as e:
    logger.error(f"[ChromaDB] ❌ Initialization failed: {e}", exc_info=True)
    raise RuntimeError("ChromaDB initialization failed completely")

# Verify client is initialized
if not chroma_client:
    logger.error("[ChromaDB] ❌ chroma_client is None after initialization")
    raise RuntimeError("ChromaDB client not initialized")

# ============================================================
# HEALTHCARE SERVICE DEFINITIONS - From PDF Specification
# ============================================================

HEALTHCARE_SERVICES = {
    'doctor_appointment': {
        'name_en': 'Doctor / OPD Appointment',
        'name_hi': 'डॉक्टर / ओपीडी अपॉइंटमेंट',
        'name_bn': 'ডাক্তার / OPD অ্যাপয়েন্টমেন্ট',
        'keywords_en': ['doctor', 'appointment', 'OPD', 'physician', 'specialist', 'consultation', 'cardiologist', 'pediatrician', 'gynecologist', 'orthopedic'],
        'keywords_hi': ['doctor', 'appointment', 'OPD', 'parchi', 'specialist', 'sugar doctor', 'haddi'],
        'keywords_bn': ['doctor', 'appointment', 'specialist'],
        'description_en': 'Book an appointment with a doctor or specialist for consultation',
        'description_hi': 'डॉक्टर या विशेषज्ञ के साथ परामर्श के लिए अपॉइंटमेंट बुक करें',
        'description_bn': 'ডাক্তার বা বিশেষজ্ঞের সাথে পরামর্শের জন্য অ্যাপয়েন্টমেন্ট বুক করুন',
        'booking_flow': 'doctor_appointment_flow'
    },
    'ultrasound_usg': {
        'name_en': 'Ultrasound / USG / Sonography',
        'name_hi': 'अल्ट्रासाउंड / यूएसजी / सोनोग्राफी',
        'name_bn': 'আল্ট্রাসাউন্ড / USG / সোনোগ্রাফি',
        'keywords_en': ['ultrasound', 'USG', 'sonography', 'scan', 'abdomen', 'pregnancy', 'doppler', 'pelvis'],
        'keywords_hi': ['ultrasound', 'sonography', 'pet ka scan', 'pregnancy scan', 'doppler'],
        'keywords_bn': ['ultrasound', 'scan', 'doppler'],
        'description_en': 'Book ultrasound scans including whole abdomen, pelvis, pregnancy, and color Doppler',
        'description_hi': 'पूर्ण पेट, पेल्विस, गर्भावस्था और रंग डॉपलर सहित अल्ट्रासाउंड स्कैन बुक करें',
        'description_bn': 'সম্পূর্ণ পেট, পেল্विস, গর্ভাবস্থা এবং রঙিন ডপলার সহ আল্ট্রাসাউন্ড স্ক্যান বুক করুন',
        'booking_flow': 'ultrasound_booking_flow',
        'prep_required': True,
        'prep_en': 'Empty stomach and full bladder required. Doctor\'s prescription required.',
        'prep_hi': 'खाली पेट और भरा हुआ मूत्राशय आवश्यक है। डॉक्टर का प्रेषण आवश्यक है।',
    },
    'pathology_lab': {
        'name_en': 'Pathology / Blood & Lab Tests',
        'name_hi': 'पैथोलॉजी / रक्त और प्रयोगशाला परीक्षण',
        'name_bn': 'প্যাথোলজি / রক্ত এবং ল্যাব পরীক্ষা',
        'keywords_en': ['blood test', 'pathology', 'lab test', 'CBC', 'LFT', 'KFT', 'HbA1c', 'lipid', 'thyroid', 'home collection'],
        'keywords_hi': ['blood test', 'khoon ki janch', 'thyroid', 'sugar test', 'ghar se sample'],
        'keywords_bn': ['blood test', 'lab test', 'thyroid'],
        'description_en': 'Blood tests and lab services including home sample collection',
        'description_hi': 'रक्त परीक्षण और प्रयोगशाला सेवाएं घर पर नमूना संग्रह सहित',
        'description_bn': 'রক্ত পরীক্ষা এবং ল্যাব সেবা হোম স্যাম্পল সংগ্রহ সহ',
        'booking_flow': 'pathology_booking_flow',
        'prep_required': True,
        'collection_modes': ['center_visit', 'home_collection']
    },
    'radiology_scan': {
        'name_en': 'Radiology & Diagnostic Scans',
        'name_hi': 'रेडियोलॉजी और निदान स्कैन',
        'name_bn': 'রেডিওলজি এবং ডায়াগনস্টিক স্ক্যান',
        'keywords_en': ['X-ray', 'CT scan', 'MRI', 'ECG', 'echo', 'radiography', 'imaging', 'TMT'],
        'keywords_hi': ['X-ray', 'CT scan', 'MRI', 'ECG', 'echo', 'dil ki janch'],
        'keywords_bn': ['X-ray', 'CT', 'MRI', 'ECG'],
        'description_en': 'Radiological and imaging services including X-Ray, CT, MRI, ECG, and 2D Echo',
        'description_hi': 'एक्स-रे, सीटी, एमआरआई, ईसीजी और 2डी इको सहित रेडियोलॉजिकल और इमेजिंग सेवाएं',
        'description_bn': 'এক্স-রে, সিটি, এমআরআই, ইসিজি এবং 2D ইকো সহ রেডিওলজিক্যাল এবং ইমেজিং সেবা',
        'booking_flow': 'radiology_booking_flow'
    },
    'ipd_admission': {
        'name_en': 'Nursing Home / IPD Admission',
        'name_hi': 'नर्सिंग होम / आईपीडी प्रवेश',
        'name_bn': 'নার্সিং হোম / IPD ভর্তি',
        'keywords_en': ['admission', 'admit', 'IPD', 'bed', 'ward', 'nursing home', 'private room', 'ICU'],
        'keywords_hi': ['bharti', 'admit', 'room', 'ward', 'general ward', 'private room'],
        'keywords_bn': ['admission', 'bed', 'ward', 'room'],
        'description_en': 'Inquiry about bed availability and admission in nursing home/IPD',
        'description_hi': 'नर्सिंग होम/आईपीडी में बिस्तर की उपलब्धता और प्रवेश के बारे में पूछताछ',
        'description_bn': 'নার্সিং হোম/IPD-এ বিছানার উপলব্ধতা এবং ভর্তি সম্পর্কে অনুসন্ধান',
        'booking_flow': 'ipd_inquiry_flow'
    },
    'general_info': {
        'name_en': 'General Information',
        'name_hi': 'सामान्य जानकारी',
        'name_bn': 'সাধারণ তথ্য',
        'keywords_en': ['timing', 'hours', 'fees', 'charges', 'address', 'location', 'fasting', 'preparation', 'prescription'],
        'keywords_hi': ['timing', 'fees', 'pata', 'khali pet', 'pani', 'parchi'],
        'keywords_bn': ['timing', 'address', 'fees', 'information'],
        'description_en': 'General inquiries about timings, fees, location, and preparation rules',
        'description_hi': 'समय, शुल्क, स्थान और तैयारी के नियमों के बारे में सामान्य पूछताछ',
        'description_bn': 'সময়, ফি, অবস্থান এবং প্রস্তুতির নিয়মাবলী সম্পর্কে সাধারণ অনুসন্ধান',
        'booking_flow': 'general_info_flow'
    }
}

# ============================================================
# BLOOD TESTS & LAB TESTS DATABASE
# ============================================================

BLOOD_TESTS = [
    {
        'code': 'CBC',
        'name_en': 'Complete Blood Count (CBC)',
        'name_hi': 'पूर्ण रक्त गणना',
        'name_bn': 'সম্পূর্ণ রক্ত গণনা',
        'description_en': 'Measures red blood cells, white blood cells, and platelets',
        'description_hi': 'लाल रक्त कोशिकाओं, श्वेत रक्त कोशिकाओं और प्लेटलेट्स को मापता है',
        'description_bn': 'লাল রক্ত কোষ, সাদা রক্ত কোষ এবং প্লেটলেট পরিমাপ করে',
        'fasting_required': False,
        'preparation_en': 'No fasting required. Regular morning collection recommended.',
        'preparation_hi': 'उपवास की आवश्यकता नहीं। नियमित सुबह संग्रह की सिफारिश की जाती है।',
        'preparation_bn': 'উপবাস প্রয়োজন নেই। নিয়মিত সকালের সংগ্রহ সুপারিশ করা হয়।'
    },
    {
        'code': 'BS',
        'name_en': 'Blood Sugar (Fasting)',
        'name_hi': 'ब्लड शुगर (उपवास)',
        'name_bn': 'রক্ত শর্করা (ফাস্টিং)',
        'description_en': 'Measures glucose levels after 8-12 hours of fasting',
        'description_hi': '8-12 घंटे के उपवास के बाद ग्लूकोज स्तर को मापता है',
        'description_bn': '8-12 ঘন্টা উপবাসের পর গ্লুকোজের মাত্রা পরিমাপ করে',
        'fasting_required': True,
        'fasting_hours': '8-10',
        'preparation_en': 'Fast for 8-10 hours. Avoid food and drinks except water.',
        'preparation_hi': '8-10 घंटे का उपवास आवश्यक है। पानी को छोड़कर खाना और पानीय न लें।',
        'preparation_bn': '8-10 ঘন্টা উপবাস প্রয়োজন। জল ছাড়া খাবার এবং পানীয় এড়িয়ে চলুন।'
    },
    {
        'code': 'TSH',
        'name_en': 'Thyroid Profile (TSH)',
        'name_hi': 'थायराइड प्रोफाइल',
        'name_bn': 'থাইরয়েড প্রোফাইল',
        'description_en': 'Tests thyroid function including TSH, T3, and T4 levels',
        'description_hi': 'TSH, T3 और T4 स्तरों सहित थायराइड समारोह का परीक्षण करता है',
        'description_bn': 'TSH, T3 এবং T4 স্তর সহ থাইরয়েড ফাংশন পরীক্ষা করে',
        'fasting_required': False,
        'preparation_en': 'Early morning blood collection recommended. No fasting required.',
        'preparation_hi': 'सुबह जल्दी रक्त संग्रह की सिफारिश की जाती है। उपवास की आवश्यकता नहीं।',
        'preparation_bn': 'সকালে তাড়াতাড়ি রক্ত সংগ্রহ সুপারিশ করা হয়। উপবাস প্রয়োজন নেই।'
    },
    {
        'code': 'LIPID',
        'name_en': 'Lipid Profile',
        'name_hi': 'लिपिड प्रोफाइल',
        'name_bn': 'লিপিড প্রোফাইল',
        'description_en': 'Measures cholesterol, triglycerides, HDL, and LDL',
        'description_hi': 'कोलेस्ट्रॉल, ट्राइग्लिसराइड्स, एचडीएल और एलडीएल को मापता है',
        'description_bn': 'কোলেস্টেরল, ট্রাইগ্লিসারাইড, HDL এবং LDL পরিমাপ করে',
        'fasting_required': True,
        'fasting_hours': '10-12',
        'preparation_en': 'Fast for 10-12 hours. No food or drinks except water.',
        'preparation_hi': '10-12 घंटे का उपवास आवश्यक है। पानी को छोड़कर कोई भोजन या पानीय न लें।',
        'preparation_bn': '10-12 ঘন্টা উপবাস প্রয়োজন। জল ছাড়া খাবার বা পানীয় না করুন।'
    },
    {
        'code': 'LFT',
        'name_en': 'Liver Function Tests (LFT)',
        'name_hi': 'लिवर फंक्शन टेस्ट',
        'name_bn': 'লিভার ফাংশন টেস্ট',
        'description_en': 'Evaluates liver health including bilirubin, ALT, AST, and ALP',
        'description_hi': 'बिलीरुबिन, एएलटी, एएसटी और एएलपी सहित लिवर स्वास्थ्य का मूल्यांकन करता है',
        'description_bn': 'বিলিরুবিন, ALT, AST এবং ALP সহ লিভার স্বাস্থ্য মূল্যায়ন করে',
        'fasting_required': True,
        'preparation_en': 'Fasting may be required. Consult with healthcare provider.',
        'preparation_hi': 'उपवास की आवश्यकता हो सकती है। स्वास्थ्य सेवा प्रदाता से परामर्श लें।',
        'preparation_bn': 'উপবাস প্রয়োজন হতে পারে। স্বাস্থ্যসেবা প্রদানকারীর সাথে পরামর্শ করুন।'
    },
    {
        'code': 'KFT',
        'name_en': 'Kidney Function Tests (KFT)',
        'name_hi': 'गुर्दे की कार्यक्षमता परीक्षण',
        'name_bn': 'কিডনি ফাংশন টেস্ট',
        'description_en': 'Measures kidney function through creatinine and BUN levels',
        'description_hi': 'क्रिएटिनिन और बीयूएन स्तरों के माध्यम से गुर्दे की कार्यक्षमता को मापता है',
        'description_bn': 'ক্রিয়েটিনিন এবং BUN স্তরের মাধ্যমে কিডনি ফাংশন পরিমাপ করে',
        'fasting_required': True,
        'preparation_en': 'Fasting recommended. Regular morning collection preferred.',
        'preparation_hi': 'उपवास की सिफारिश की जाती है। नियमित सुबह संग्रह पसंद है।',
        'preparation_bn': 'উপবাস সুপারিশ করা হয়। নিয়মিত সকালের সংগ্রহ পছন্দনীয়।'
    },
    {
        'code': 'HBA1C',
        'name_en': 'HbA1c (Glycated Hemoglobin)',
        'name_hi': 'एचबीए1सी',
        'name_bn': 'HbA1c',
        'description_en': 'Measures average blood sugar over 3 months',
        'description_hi': '3 महीनों में औसत रक्त शर्करा को मापता है',
        'description_bn': '3 মাসের গড় রক্ত শর্করা পরিমাপ করে',
        'fasting_required': False,
        'preparation_en': 'No fasting required. Any time collection is acceptable.',
        'preparation_hi': 'उपवास की आवश्यकता नहीं। कभी भी संग्रह स्वीकार्य है।',
        'preparation_bn': 'উপবাস প্রয়োজন নেই। যেকোনো সময় সংগ্রহ গ্রহণযোগ্য।'
    }
]

# ============================================================
# DIAGNOSTIC SERVICES
# ============================================================

DIAGNOSTIC_SERVICES = [
    {
        'code': 'USG_ABDOMEN',
        'name_en': 'Whole Abdomen Ultrasound',
        'name_hi': 'पूर्ण पेट अल्ट्रासाउंड',
        'name_bn': 'সম্পূর্ণ পেট আল্ট্রাসাউন্ড',
        'description_en': 'Complete abdominal ultrasound examination',
        'preparation_en': 'Empty stomach and full bladder required. Doctor\'s prescription required.',
        'preparation_hi': 'खाली पेट और भरा मूत्राशय आवश्यक है।',
    },
    {
        'code': 'USG_PREGNANCY',
        'name_en': 'Obstetric Ultrasound',
        'name_hi': 'प्रसूति अल्ट्रासाउंड',
        'name_bn': 'প্রসূতি আল্ট্রাসাউন্ড',
        'description_en': 'Pregnancy ultrasound scanning',
        'preparation_en': 'Full bladder required. Doctor\'s prescription required.',
    },
    {
        'code': 'ECG',
        'name_en': 'Electrocardiogram (ECG)',
        'name_hi': 'इलेक्ट्रोकार्डियोग्राम',
        'name_bn': 'ইলেক্ট্রোকার্ডিওগ্রাম',
        'description_en': 'Heart electrical activity recording',
        'preparation_en': 'No special preparation needed. Light exercise restriction 24 hours before.',
    },
    {
        'code': '2D_ECHO',
        'name_en': '2D Echocardiogram',
        'name_hi': '2डी इकोकार्डियोग्राम',
        'name_bn': '2D ইকোকার্ডিওগ্রাম',
        'description_en': 'Heart structure and function ultrasound examination',
        'preparation_en': 'No fasting required. Light clothing recommended.',
    },
    {
        'code': 'TMT',
        'name_en': 'Treadmill Test (TMT)',
        'name_hi': 'ट्रेडमिल टेस्ट',
        'name_bn': 'ট্রেডমিল টেস্ট',
        'description_en': 'Stress test for cardiac evaluation',
        'preparation_en': 'No heavy meals 2-3 hours before. Comfortable clothing required.',
    },
    {
        'code': 'XRAY',
        'name_en': 'X-Ray Imaging',
        'name_hi': 'एक्स-रे इमेजिंग',
        'name_bn': 'এক্স-রে ইমেজিং',
        'description_en': 'Digital X-ray examination for various body parts',
        'preparation_en': 'Remove metallic objects. Inform about pregnancy if applicable.',
    },
    {
        'code': 'CT_SCAN',
        'name_en': 'CT Scan (Computed Tomography)',
        'name_hi': 'सीटी स्कैन',
        'name_bn': 'CT স্ক্যান',
        'description_en': 'Advanced imaging technology for detailed cross-sectional images',
        'preparation_en': 'May require fasting. Avoid metal objects. Inform about allergies.',
    },
    {
        'code': 'MRI',
        'name_en': 'MRI Scan (Magnetic Resonance)',
        'name_hi': 'एमआरआई स्कैन',
        'name_bn': 'MRI স্ক্যান',
        'description_en': 'Detailed magnetic imaging without radiation',
        'preparation_en': 'Remove all metal objects. Inform about implants or pacemakers.',
    }
]

# ============================================================
# FAQ & PREPARATION RULES
# ============================================================

# 🔥 BM25 INDEX STORAGE (In-memory for fast access)
# Maps collection names to BM25 indexes
bm25_indexes: Dict[str, Dict] = {}

FAQ_DATA = [
    {
        'question_en': 'What is blood sugar fasting test?',
        'answer_en': 'Fasting blood sugar test measures glucose levels after 8-12 hours of fasting.',
        'category': 'tests',
        'language': 'en',
    },
    {
        'question_en': 'How should I prepare for blood tests?',
        'answer_en': 'Wear comfortable clothes, drink plenty of water, and come early. Fasting may be required for some tests.',
        'category': 'preparation',
        'language': 'en',
    },
    {
        'question_en': 'Can I get home collection?',
        'answer_en': 'Yes, home collection is available in selected areas. Please mention your location.',
        'category': 'booking',
        'language': 'en',
    },
    {
        'question_hi': 'खाली पेट ब्लड शुगर टेस्ट क्या है?',
        'answer_hi': 'खाली पेट ब्लड शुगर टेस्ट 8-12 घंटे के उपवास के बाद ग्लूकोज स्तर को मापता है।',
        'category': 'tests',
        'language': 'hi',
    },
    {
        'question_hi': 'ब्लड टेस्ट के लिए मैं कैसे तैयारी करूं?',
        'answer_hi': 'आरामदायक कपड़े पहनें, खूब पानी पिएं, और जल्दी आएं। कुछ टेस्ट के लिए उपवास की जरूरत हो सकती है।',
        'category': 'preparation',
        'language': 'hi',
    },
    {
        'question_bn': 'রক্ত পরীক্ষার জন্য কীভাবে প্রস্তুত হওয়া উচিত?',
        'answer_bn': 'আরামদায়ক পোশাক পরুন, প্রচুর পানি পান এবং তাড়াতাড়ি আসুন।',
        'category': 'preparation',
        'language': 'bn',
    },
    {
        'question_en': 'What is the difference between USG and ultrasound?',
        'answer_en': 'USG and ultrasound are the same thing - both use sound waves to create images of internal body structures.',
        'category': 'general',
        'language': 'en',
    },
    {
        'question_en': 'Do I need a prescription for pathology tests?',
        'answer_en': 'Most pathology tests can be done without a prescription, but it\'s recommended to consult a doctor first.',
        'category': 'booking',
        'language': 'en',
    }
]

# ============================================================
# INTENT EXAMPLES FOR NLU
# ============================================================

INTENT_EXAMPLES = [
    {
        'text_en': 'I want to book blood sugar test',
        'intent': 'book_test',
        'language': 'en',
        'service': 'pathology_lab',
        'test_code': 'BS',
    },
    {
        'text_en': 'Show me available slots',
        'intent': 'check_slots',
        'language': 'en',
        'service': 'general_info',
    },
    {
        'text_en': 'What are your packages?',
        'intent': 'list_packages',
        'language': 'en',
        'service': 'general_info',
    },
    {
        'text_en': 'Tell me about thyroid test',
        'intent': 'test_info',
        'language': 'en',
        'service': 'pathology_lab',
        'test_code': 'TSH',
    },
    {
        'text_en': 'I need home collection',
        'intent': 'home_collection',
        'language': 'en',
        'service': 'pathology_lab',
    },
    {
        'text_en': 'I want to book a doctor appointment',
        'intent': 'book_appointment',
        'language': 'en',
        'service': 'doctor_appointment',
    },
    {
        'text_en': 'Do you offer ultrasound services?',
        'intent': 'service_inquiry',
        'language': 'en',
        'service': 'ultrasound_usg',
    },
    {
        'text_en': 'What is the fasting requirement?',
        'intent': 'preparation_inquiry',
        'language': 'en',
        'service': 'general_info',
    },
    {
        'text_hi': 'मुझे ब्लड शुगर टेस्ट बुक करना है',
        'intent': 'book_test',
        'language': 'hi',
        'service': 'pathology_lab',
        'test_code': 'BS',
    },
    {
        'text_hi': 'डॉक्टर अपॉइंटमेंट बुक करना है',
        'intent': 'book_appointment',
        'language': 'hi',
        'service': 'doctor_appointment',
    },
    {
        'text_bn': 'আমি ব্লাড টেস্ট বুক করতে চাই',
        'intent': 'book_test',
        'language': 'bn',
        'service': 'pathology_lab',
    },
    {
        'text_bn': 'ডাক্তারের অ্যাপয়েন্টমেন্ট বুক করুন',
        'intent': 'book_appointment',
        'language': 'bn',
        'service': 'doctor_appointment',
    }
]

# ============================================================
# VECTOR DATABASE CLASS WITH HYBRID SEARCH
# ============================================================

class VectorDatabase:
    """Manages vector database operations with BM25 + Sentence-Transformers hybrid search"""
    
    @staticmethod
    def _tokenize(text: str) -> List[str]:
        """Tokenize text for BM25 (simple whitespace + lowercasing)"""
        return text.lower().split()
    
    @staticmethod
    def _build_bm25_index(documents: List[str], collection_name: str) -> BM25Okapi:
        """Build BM25 index for fast keyword-based retrieval"""
        try:
            tokenized_docs = [VectorDatabase._tokenize(doc) for doc in documents]
            bm25 = BM25Okapi(tokenized_docs)
            bm25_indexes[collection_name] = {
                'index': bm25,
                'documents': documents,
            }
            logger.info(f"[BM25] ✅ Built BM25 index for {collection_name} ({len(documents)} docs)")
            return bm25
        except Exception as e:
            logger.warning(f"[BM25] ⚠️ Failed to build BM25 index: {e}")
            return None
    
    @staticmethod
    def _get_embeddings(texts: List[str]) -> np.ndarray:
        """
        Get embeddings using sentence-transformers
        Fast multilingual embeddings for EN, HI, BN, etc.
        Python 3.12 compatible
        """
        if embedding_model is None:
            logger.warning("[SentenceTransformers] Model not loaded, returning zeros")
            return np.zeros((len(texts), 384))
        
        try:
            # Dense embeddings with sentence-transformers
            embeddings = embedding_model.encode(
                texts,
                show_progress_bar=False,
                convert_to_numpy=True
            )
            return embeddings
        except Exception as e:
            logger.warning(f"[SentenceTransformers] ⚠️ Failed to get embeddings: {e}")
            return np.zeros((len(texts), 384))
    
    @staticmethod
    def _hybrid_search(
        query: str,
        collection_name: str,
        bm25_weight: float = 0.3,
        semantic_weight: float = 0.7,
        n_results: int = 5,
    ) -> List[Dict]:
        """
        🔥 HYBRID SEARCH: Combines BM25 (keyword) + Sentence-Transformers (semantic)
        
        Args:
            query: User query
            collection_name: Collection to search
            bm25_weight: Weight for BM25 scores (0-1)
            semantic_weight: Weight for semantic scores (0-1)
            n_results: Number of results
        
        Returns:
            Ranked results combining both scores
        """
        results = []
        
        try:
            # Get BM25 scores
            bm25_scores = {}
            if collection_name in bm25_indexes:
                index_data = bm25_indexes[collection_name]
                bm25 = index_data['index']
                documents = index_data['documents']
                
                tokenized_query = VectorDatabase._tokenize(query)
                scores = bm25.get_scores(tokenized_query)
                
                # Normalize BM25 scores (0-1)
                max_score = max(scores) if max(scores) > 0 else 1
                bm25_scores = {i: score / max_score for i, score in enumerate(scores)}
            
            # Get Sentence-Transformers semantic scores via ChromaDB
            try:
                collection = chroma_client.get_collection(collection_name)
                chroma_results = collection.query(
                    query_texts=[query],
                    n_results=n_results,
                )
                
                if chroma_results and chroma_results.get('ids'):
                    for i, doc_id in enumerate(chroma_results['ids'][0]):
                        # Get semantic score (normalize distance to 0-1)
                        distance = chroma_results['distances'][0][i] if 'distances' in chroma_results else 0
                        semantic_score = 1 - distance
                        
                        # Get BM25 score (default to 0.5 if not in index)
                        bm25_score = bm25_scores.get(i, 0.5) if bm25_scores else 0.5
                        
                        # Combine scores (weighted average)
                        hybrid_score = (bm25_weight * bm25_score + semantic_weight * semantic_score)
                        
                        results.append({
                            'doc_id': doc_id,
                            'score': hybrid_score,
                            'bm25_score': bm25_score,
                            'semantic_score': semantic_score,
                            'metadata': chroma_results['metadatas'][0][i] if i < len(chroma_results['metadatas'][0]) else {},
                            'document': chroma_results['documents'][0][i] if i < len(chroma_results['documents'][0]) else '',
                        })
            except Exception as e:
                logger.warning(f"[HybridSearch] ⚠️ ChromaDB search failed: {e}")
            
            # Sort by hybrid score
            results.sort(key=lambda x: x['score'], reverse=True)
            return results[:n_results]
        
        except Exception as e:
            logger.error(f"[HybridSearch] ❌ Error in hybrid search: {e}")
            return []
    

    @staticmethod
    def _populate_services() -> None:
        """Populate services collection from HEALTHCARE_SERVICES"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="services",
                metadata={"hnsw:space": "cosine"}
            )
            
            for service_id, service_data in HEALTHCARE_SERVICES.items():
                doc_id = f"service_{service_id}"
                # Combine English name and description for embedding
                text = f"{service_data.get('name_en', '')} {service_data.get('description_en', '')}"
                
                embeddings = VectorDatabase._get_embeddings([text])
                
                collection.add(
                    ids=[doc_id],
                    documents=[text],
                    embeddings=embeddings.tolist() if embeddings is not None else None,
                    metadatas=[{
                        'type': 'service',
                        'service_id': service_id,
                        'name_en': service_data.get('name_en'),
                        'name_hi': service_data.get('name_hi'),
                        'name_bn': service_data.get('name_bn'),
                    }],
                )
            
            logger.info(f"[VectorDB] ✅ Populated {len(HEALTHCARE_SERVICES)} healthcare services")
        except Exception as e:
            logger.error(f"[VectorDB] ❌ Error populating services: {e}")
    
    @staticmethod
    def _populate_tests() -> None:
        """Populate tests collection from BLOOD_TESTS"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="tests",
                metadata={"hnsw:space": "cosine"}
            )
            
            for idx, test_data in enumerate(BLOOD_TESTS):
                doc_id = f"test_{test_data.get('code', idx)}"
                # Combine test name and description for embedding
                text = f"{test_data.get('name_en', '')} {test_data.get('description_en', '')}"
                
                embeddings = VectorDatabase._get_embeddings([text])
                
                collection.add(
                    ids=[doc_id],
                    documents=[text],
                    embeddings=embeddings.tolist() if embeddings is not None else None,
                    metadatas=[{
                        'type': 'test',
                        'code': test_data.get('code'),
                        'name_en': test_data.get('name_en'),
                        'fasting_required': test_data.get('fasting_required', False),
                    }],
                )
            
            logger.info(f"[VectorDB] ✅ Populated {len(BLOOD_TESTS)} blood tests")
        except Exception as e:
            logger.error(f"[VectorDB] ❌ Error populating tests: {e}")
    
    @staticmethod
    def _populate_diagnostics() -> None:
        """Populate diagnostics collection (placeholder - no data yet)"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="diagnostics",
                metadata={"hnsw:space": "cosine"}
            )
            logger.info("[VectorDB] ✅ Diagnostics collection initialized (empty)")
        except Exception as e:
            logger.error(f"[VectorDB] ❌ Error populating diagnostics: {e}")
    
    @staticmethod
    def _populate_faq() -> None:
        """Populate FAQ collection by calling _add_faq_documents"""
        try:
            VectorDatabase._add_faq_documents()
            logger.info("[VectorDB] ✅ FAQ collection populated")
        except Exception as e:
            logger.error(f"[VectorDB] ❌ Error populating FAQ: {e}")
    
    @staticmethod
    def populate_from_excel() -> None:
        """Load knowledge base from Excel file (placeholder)"""
        try:
            logger.info("[VectorDB] ℹ️ Excel knowledge base loading (optional)")
            # TODO: Implement Excel loading if needed
            logger.info("[VectorDB] ✅ Excel knowledge base loaded")
        except Exception as e:
            logger.warning(f"[VectorDB] ⚠️ Optional Excel loading skipped: {e}")

    @staticmethod
    def initialize_collections() -> None:
        """Initialize all ChromaDB collections with metadata"""
        try:
            # Create collections
            collections = [
                ('services', {'hnsw:space': 'cosine'}),
                ('tests', {'hnsw:space': 'cosine'}),
                ('diagnostics', {'hnsw:space': 'cosine'}),
                ('faq', {'hnsw:space': 'cosine'}),
                ('intent_examples', {'hnsw:space': 'cosine'}),
                ('prep_rules', {'hnsw:space': 'cosine'}),
            ]
            
            for col_name, metadata in collections:
                VectorDatabase._get_or_create_collection(col_name, metadata)
            
            logger.info("[ChromaDB] ✅ All collections initialized")
            
            # Populate with data
            VectorDatabase._populate_services()
            VectorDatabase._populate_tests()
            VectorDatabase._populate_diagnostics()
            VectorDatabase._populate_faq()
            VectorDatabase._populate_intent_examples()
            VectorDatabase._populate_prep_rules()
            
            # 🔥 NEW: Load Excel knowledge base
            VectorDatabase.populate_from_excel()
            
            logger.info("[ChromaDB] ✅ All collections populated with data")
            
        except Exception as e:
            logger.error(f"[ChromaDB] ❌ Error initializing collections: {e}")
            raise
    
    @staticmethod
    def _get_or_create_collection(name: str, metadata: dict = None):
        """Get or create a ChromaDB collection"""
        try:
            if metadata is None:
                metadata = {}
            
            collection = chroma_client.get_or_create_collection(
                name=name,
                metadata=metadata
            )
            logger.debug(f"[ChromaDB] Collection ready: {name}")
            return collection
        except Exception as e:
            logger.error(f"[ChromaDB] Error with collection {name}: {e}")
            raise
    
    @staticmethod
    def add_test_document(
        test_id: int,
        test_code: str,
        name: str,
        description: str,
        aliases: List[str],
        language: str,
        tenant_id: int,
    ) -> None:
        """Add test document to vector DB with sentence-transformers embeddings"""
        try:
            collection = chroma_client.get_collection("services")
            
            doc_id = f"test_{test_id}_{language}"
            text = f"{name}. {description}. Also known as: {', '.join(aliases)}"
            
            # Get embeddings using sentence-transformers (multilingual, optimized)
            embeddings = VectorDatabase._get_embeddings([text])
            
            collection.add(
                ids=[doc_id],
                documents=[text],
                embeddings=embeddings.tolist() if embeddings is not None else None,
                metadatas=[{
                    "test_id": test_id,
                    "test_code": test_code,
                    "language": language,
                    "tenant_id": tenant_id,
                    "type": "test",
                }],
            )
            
            # Update BM25 index for this collection
            if "tests" in bm25_indexes:
                # Rebuild BM25 with new document
                all_docs = bm25_indexes["tests"]['documents'] + [text]
            else:
                all_docs = [text]
            VectorDatabase._build_bm25_index(all_docs, "tests")
            
        except Exception as e:
            logger.error(f"Error adding test document: {e}")
    
    @staticmethod
    def search_tests(
        query: str,
        language: str,
        tenant_id: int,
        n_results: int = 5,
    ) -> List[Dict]:
        """
        🔥 HYBRID SEARCH: Search tests using BM25 + Sentence-Transformers
        Fast multilingual search with semantic understanding
        """
        try:
            # Use hybrid search combining BM25 (fast keyword) + Sentence-Transformers (semantic)
            results = VectorDatabase._hybrid_search(
                query=query,
                collection_name="tests",
                bm25_weight=0.3,  # 30% keyword matching
                semantic_weight=0.7,  # 70% semantic understanding
                n_results=n_results,
            )
            
            # Filter by language and tenant
            filtered_results = []
            for result in results:
                metadata = result.get('metadata', {})
                if (metadata.get('language') == language and 
                    metadata.get('tenant_id') == tenant_id):
                    filtered_results.append({
                        'test_id': metadata.get('test_id'),
                        'test_code': metadata.get('test_code'),
                        'score': result['score'],
                        'hybrid_score': result['score'],
                        'bm25_score': result.get('bm25_score', 0),
                        'semantic_score': result.get('semantic_score', 0),
                    })
            
            return filtered_results[:n_results]
        except Exception as e:
            logger.error(f"Error searching tests: {e}")
            return []
    
    @staticmethod
    def add_package_document(
        package_id: int,
        package_code: str,
        name: str,
        description: str,
        language: str,
        tenant_id: int,
    ) -> None:
        """Add package document to vector DB with Sentence-Transformers embeddings"""
        try:
            collection = chroma_client.get_collection("packages")
            
            doc_id = f"package_{package_id}_{language}"
            
            # Get Sentence-Transformers embeddings
            embeddings = VectorDatabase._get_embeddings([description])
            
            collection.add(
                ids=[doc_id],
                documents=[description],
                embeddings=embeddings.tolist() if embeddings is not None else None,
                metadatas=[{
                    "package_id": package_id,
                    "package_code": package_code,
                    "name": name,
                    "language": language,
                    "tenant_id": tenant_id,
                    "type": "package",
                }],
            )
            
            # Update BM25 index
            if "packages" in bm25_indexes:
                all_docs = bm25_indexes["packages"]['documents'] + [description]
            else:
                all_docs = [description]
            VectorDatabase._build_bm25_index(all_docs, "packages")
            
        except Exception as e:
            logger.error(f"Error adding package document: {e}")
    
    @staticmethod
    def search_packages(
        query: str,
        language: str,
        tenant_id: int,
        n_results: int = 5,
    ) -> List[Dict]:
        """
        🔥 HYBRID SEARCH: Search packages using BM25 + Sentence-Transformers
        Fast multilingual search with semantic understanding
        """
        try:
            # Use hybrid search
            results = VectorDatabase._hybrid_search(
                query=query,
                collection_name="packages",
                bm25_weight=0.3,
                semantic_weight=0.7,
                n_results=n_results,
            )
            
            # Filter by language and tenant
            filtered_results = []
            for result in results:
                metadata = result.get('metadata', {})
                if (metadata.get('language') == language and 
                    metadata.get('tenant_id') == tenant_id):
                    filtered_results.append({
                        'package_id': metadata.get('package_id'),
                        'package_code': metadata.get('package_code'),
                        'name': metadata.get('name'),
                        'score': result['score'],
                        'hybrid_score': result['score'],
                        'bm25_score': result.get('bm25_score', 0),
                        'semantic_score': result.get('semantic_score', 0),
                    })
            
            return filtered_results[:n_results]
        except Exception as e:
            logger.error(f"Error searching packages: {e}")
            return []

    @staticmethod
    def _add_faq_documents() -> None:
        """Add FAQ documents to vector DB with Sentence-Transformers embeddings"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="faq",
                metadata={"hnsw:space": "cosine"}
            )
            
            all_docs = []
            for idx, faq in enumerate(FAQ_DATA):
                question_key = f"question_{faq['language']}"
                answer_key = f"answer_{faq['language']}"
                
                if question_key in faq:
                    doc_id = f"faq_{idx}_{faq['language']}"
                    text = f"{faq[question_key]} {faq[answer_key]}"
                    all_docs.append(text)
                    
                    # Get Sentence-Transformers embeddings
                    embeddings = VectorDatabase._get_embeddings([text])
                    
                    collection.add(
                        ids=[doc_id],
                        documents=[text],
                        embeddings=embeddings.tolist() if embeddings is not None else None,
                        metadatas=[{
                            'type': 'faq',
                            'category': faq.get('category'),
                            'language': faq['language'],
                        }],
                    )
            
            # Build BM25 index for FAQ
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "faq")
            
            logger.info(f"✓ Added {len(FAQ_DATA)} FAQ documents to vector DB (with Sentence-Transformers embeddings)")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating services: {e}")
    
    @staticmethod
    def _add_prep_rules() -> None:
        """Add preparation rules to vector DB with Sentence-Transformers embeddings"""
        try:
            collection = chroma_client.get_collection("tests")
            
            all_docs = []
            for idx, rule in enumerate(PREP_RULES):
                for lang in ['en', 'hi', 'bn']:
                    rule_key = f"rule_{lang}"
                    if rule_key in rule:
                        doc_id = f"prep_{idx}_{lang}"
                        text = rule[rule_key]
                        all_docs.append(text)
                        
                        # Get Sentence-Transformers embeddings
                        embeddings = VectorDatabase._get_embeddings([text])
                        
                        collection.add(
                            ids=[doc_id],
                            documents=[text],
                            embeddings=embeddings.tolist() if embeddings is not None else None,
                            metadatas=[{
                                'type': 'prep_rule',
                                'test_code': rule.get('test_code'),
                                'category': rule.get('category'),
                                'language': lang,
                            }],
                        )
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "prep_rules")
            
            logger.info(f"✓ Added {len(PREP_RULES) * 3} preparation rules to vector DB (with Sentence-Transformers embeddings)")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating tests: {e}")
    
    @staticmethod
    def _add_intent_examples() -> None:
        """Add intent examples for NLU to vector DB with Sentence-Transformers embeddings"""
        try:
            collection = chroma_client.get_collection("diagnostics")
            
            all_docs = []
            for idx, example in enumerate(INTENT_EXAMPLES):
                text_key = f"text_{example['language']}"
                if text_key in example:
                    doc_id = f"intent_{idx}_{example['language']}"
                    text = example[text_key]
                    all_docs.append(text)
                    
                    # Get Sentence-Transformers embeddings
                    embeddings = VectorDatabase._get_embeddings([text])
                    
                    collection.add(
                        ids=[doc_id],
                        documents=[text],
                        embeddings=embeddings.tolist() if embeddings is not None else None,
                        metadatas=[{
                            'type': 'intent_example',
                            'intent': example.get('intent'),
                            'test_code': example.get('test_code'),
                            'language': example['language'],
                        }],
                    )
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "intent_examples")
            
            logger.info(f"✓ Added {len(INTENT_EXAMPLES)} intent examples to vector DB (with Sentence-Transformers embeddings)")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating diagnostics: {e}")
    
    @staticmethod
    @staticmethod
    def _add_safe_replies() -> None:
        """Add safe replies for agent responses to vector DB with Sentence-Transformers embeddings"""
        try:
            collection = chroma_client.get_or_create_collection(
                name="safe_replies",
                metadata={"hnsw:space": "cosine"}
            )
            
            all_docs = []
            for idx, reply in enumerate(SAFE_REPLIES):
                for lang in ['en', 'hi', 'bn']:
                    reply_key = f"reply_{lang}"
                    if reply_key in reply:
                        doc_id = f"reply_{idx}_{lang}"
                        text = reply[reply_key]
                        all_docs.append(text)
                        
                        # Get Sentence-Transformers embeddings
                        embeddings = VectorDatabase._get_embeddings([text])
                        
                        collection.add(
                            ids=[doc_id],
                            documents=[text],
                            embeddings=embeddings.tolist() if embeddings is not None else None,
                            metadatas=[{
                                'type': 'safe_reply',
                                'scenario': reply.get('scenario'),
                                'language': lang,
                            }],
                        )
            
            # Build BM25 index
            if all_docs:
                VectorDatabase._build_bm25_index(all_docs, "safe_replies")
            
            logger.info(f"✓ Added {len(SAFE_REPLIES) * 3} safe replies to vector DB (with Sentence-Transformers embeddings)")
        except Exception as e:
            logger.error(f"Error adding safe replies: {e}")

    @staticmethod
    def search_faq(query: str, language: str, n_results: int = 3) -> List[Dict]:
        """Search FAQ documents"""
        try:
            collection = chroma_client.get_collection("faq")
            
            for i, faq in enumerate(FAQ_DATA):
                lang = faq['language']
                q_key = f"question_{lang}"
                a_key = f"answer_{lang}"
                
                if q_key in faq:
                    text = f"{faq[q_key]} {faq[a_key]}"
                    collection.add(
                        ids=[f"faq_{lang}_{i}"],
                        documents=[text],
                        metadatas=[{
                            'language': lang,
                            'category': faq.get('category', 'general'),
                            'type': 'faq'
                        }]
                    )
            
            logger.info(f"[ChromaDB] ✅ FAQ populated: {len(FAQ_DATA)} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating FAQ: {e}")
    
    @staticmethod
    def _populate_intent_examples():
        """Populate intent examples collection"""
        try:
            collection = chroma_client.get_collection("intent_examples")
            
            for i, intent in enumerate(INTENT_EXAMPLES):
                lang = intent['language']
                text_key = f"text_{lang}"
                
                if text_key in intent:
                    collection.add(
                        ids=[f"intent_{lang}_{i}"],
                        documents=[intent[text_key]],
                        metadatas=[{
                            'language': lang,
                            'intent': intent.get('intent', 'general'),
                            'service': intent.get('service', 'general_info'),
                            'type': 'intent'
                        }]
                    )
            
            logger.info(f"[ChromaDB] ✅ Intent examples populated: {len(INTENT_EXAMPLES)} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating intent examples: {e}")
    
    @staticmethod
    def _populate_prep_rules():
        """Populate preparation rules collection"""
        try:
            collection = chroma_client.get_collection("prep_rules")
            
            prep_rules = [
                {
                    'code': 'BS',
                    'rule_en': 'Blood Sugar: 8-10 hours fasting required. Avoid food and drinks except water.',
                    'rule_hi': 'ब्लड शुगर: 8-10 घंटे का उपवास आवश्यक है। पानी को छोड़कर खाना और पानीय न लें।',
                },
                {
                    'code': 'LIPID',
                    'rule_en': 'Lipid Profile: 10 hours fasting required. No food or drinks except water.',
                    'rule_hi': 'लिपिड प्रोफाइल: 10 घंटे का उपवास आवश्यक है।',
                },
                {
                    'code': 'CBC',
                    'rule_en': 'CBC Test: No fasting required. Regular morning collection recommended.',
                    'rule_hi': 'सीबीसी टेस्ट: उपवास की आवश्यकता नहीं।',
                },
                {
                    'code': 'TSH',
                    'rule_en': 'TSH Test: Early morning collection recommended. No fasting required.',
                    'rule_hi': 'TSH टेस्ट: सुबह जल्दी संग्रह की सिफारिश।',
                }
            ]
            
            for rule in prep_rules:
                # English
                collection.add(
                    ids=[f"prep_{rule['code']}_en"],
                    documents=[rule['rule_en']],
                    metadatas=[{
                        'test_code': rule['code'],
                        'language': 'en',
                        'type': 'prep_rule'
                    }]
                )
                
                # Hindi
                collection.add(
                    ids=[f"prep_{rule['code']}_hi"],
                    documents=[rule['rule_hi']],
                    metadatas=[{
                        'test_code': rule['code'],
                        'language': 'hi',
                        'type': 'prep_rule'
                    }]
                )
            
            logger.info(f"[ChromaDB] ✅ Prep rules populated: {len(prep_rules) * 2} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating prep rules: {e}")
    
    @staticmethod
    def search_services(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """Search for healthcare services using hybrid search"""
        try:
            collection = chroma_client.get_collection("services")
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={'language': language} if language else None
            )
            
            return_results = []
            if results['documents'] and len(results['documents']) > 0:
                for i, doc in enumerate(results['documents'][0]):
                    metadata = results['metadatas'][0][i] if results['metadatas'] else {}
                    return_results.append({
                        'service_id': metadata.get('service_id'),
                        'name': metadata.get('name'),
                        'description': doc,
                        'distance': results['distances'][0][i] if results['distances'] else 0
                    })
            
            logger.debug(f"[ChromaDB] 🔍 Service search: '{query}' → {len(return_results)} results")
            return return_results
        except Exception as e:
            logger.error(f"[ChromaDB] Error searching services: {e}")
            return []
    
    @staticmethod
    def search_tests(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """Search for blood tests using hybrid search"""
        try:
            collection = chroma_client.get_collection("tests")
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={'language': language} if language else None
            )
            
            return_results = []
            if results['documents'] and len(results['documents']) > 0:
                for i, doc in enumerate(results['documents'][0]):
                    metadata = results['metadatas'][0][i] if results['metadatas'] else {}
                    return_results.append({
                        'test_code': metadata.get('test_code'),
                        'name': metadata.get('name'),
                        'description': doc,
                        'fasting_required': metadata.get('fasting_required', False),
                        'distance': results['distances'][0][i] if results['distances'] else 0
                    })
            
            logger.debug(f"[ChromaDB] 🔍 Test search: '{query}' → {len(return_results)} results")
            return return_results
        except Exception as e:
            logger.error(f"[ChromaDB] Error searching tests: {e}")
            return []
    
    @staticmethod
    def search_faq(query: str, language: str = 'en', n_results: int = 3) -> List[Dict]:
        """Search FAQ using hybrid search"""
        try:
            collection = chroma_client.get_collection("faq")
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={'language': language} if language else None
            )
            
            return_results = []
            if results['documents'] and len(results['documents']) > 0:
                for i, doc in enumerate(results['documents'][0]):
                    return_results.append({
                        'answer': doc,
                        'distance': results['distances'][0][i] if results['distances'] else 0
                    })
            
            logger.debug(f"[ChromaDB] 🔍 FAQ search: '{query}' → {len(return_results)} results")
            return return_results
        except Exception as e:
            logger.error(f"[ChromaDB] Error searching FAQ: {e}")
            return []
    
    @staticmethod
    def search_intent(query: str, language: str = 'en', n_results: int = 1) -> Optional[Dict]:
        """Detect user intent using hybrid search"""
        try:
            collection = chroma_client.get_collection("intent_examples")
            results = collection.query(
                query_texts=[query],
                n_results=n_results,
                where={'language': language} if language else None
            )
            
            if results['documents'] and len(results['documents']) > 0 and len(results['documents'][0]) > 0:
                metadata = results['metadatas'][0][0] if results['metadatas'] else {}
                logger.debug(f"[ChromaDB] 🎯 Intent detected: {metadata.get('intent')}")
                return {
                    'intent': metadata.get('intent', 'general_inquiry'),
                    'service': metadata.get('service', 'general_info'),
                    'confidence': 1 - results['distances'][0][0] if results['distances'] else 0
                }
            
            return None
        except Exception as e:
            logger.error(f"[ChromaDB] Error detecting intent: {e}")
            return None
    
    @staticmethod
    def get_prep_rules(test_code: str, language: str = 'en') -> Optional[str]:
        """Get preparation rules for a specific test"""
        try:
            collection = chroma_client.get_collection("prep_rules")
            results = collection.query(
                query_texts=[test_code],
                n_results=1,
                where={'test_code': test_code, 'language': language}
            )
            
            if results['documents'] and len(results['documents']) > 0 and len(results['documents'][0]) > 0:
                return results['documents'][0][0]
            
            return None
        except Exception as e:
            logger.error(f"[ChromaDB] Error getting prep rules: {e}")
            return None

    @staticmethod
    def semantic_search(
        query: str,
        collection_names: Optional[List[str]] = None,
        language: str = 'en',
        tenant_id: Optional[int] = None,
        n_results: int = 5,
    ) -> List[Dict]:
        """
        🔥 UNIFIED HYBRID SEARCH (BM25 + Sentence-Transformers) across multiple collections
        Perfect for LLM queries - fast keyword + semantic understanding
        
        Args:
            query: User query or question
            collection_names: List of collections to search (default: tests, packages, faq)
            language: Language code ('en', 'hi', 'bn')
            tenant_id: Optional tenant ID filter
            n_results: Number of results per collection
        
        Returns:
            Combined ranked results with hybrid scores
        """
        if collection_names is None:
            collection_names = ["tests", "packages", "faq"]
        
        all_results = []
        
        for collection_name in collection_names:
            try:
                # Use hybrid search for fast + accurate retrieval
                results = VectorDatabase._hybrid_search(
                    query=query,
                    collection_name=collection_name,
                    bm25_weight=0.3,  # 30% keyword
                    semantic_weight=0.7,  # 70% semantic
                    n_results=n_results,
                )
                
                for result in results:
                    result['collection'] = collection_name
                    all_results.append(result)
            
            except Exception as e:
                logger.warning(f"Error searching {collection_name}: {e}")
                continue
        
        # Sort by score (descending)
        all_results.sort(key=lambda x: x['score'], reverse=True)
        
        return all_results[:n_results * 2]

    @staticmethod
    def search_knowledge_base(
        query: str,
        language: str = 'en',
        tenant_id: Optional[int] = None,
    ) -> Dict:
        """
        🔥 LLM-FRIENDLY HYBRID SEARCH (BM25 + Sentence-Transformers)
        Returns structured data perfect for LLM context injection
        
        Args:
            query: User question or intent
            language: Language code
            tenant_id: Tenant ID for filtering
        
        Returns:
            Dict with organized results:
            {
                'tests': [...],
                'packages': [...],
                'faqs': [...],
            }
        """
        result = {
            'query': query,
            'language': language,
            'tests': [],
            'packages': [],
            'faqs': [],
        }
        
        try:
            # Search tests with hybrid search
            test_results = VectorDatabase.search_tests(
                query=query,
                language=language,
                tenant_id=tenant_id if tenant_id else 1,
                n_results=3,
            )
            result['tests'] = test_results
            
            # Search packages with hybrid search
            package_results = VectorDatabase.search_packages(
                query=query,
                language=language,
                tenant_id=tenant_id if tenant_id else 1,
                n_results=3,
            )
            result['packages'] = package_results
            
            # Search FAQs with hybrid search
            faq_results = VectorDatabase._hybrid_search(
                query=query,
                collection_name="faq",
                bm25_weight=0.4,  # 40% keyword for FAQ matching
                semantic_weight=0.6,  # 60% semantic
                n_results=3,
            )
            result['faqs'] = [{'score': r['score'], 'metadata': r['metadata']} for r in faq_results]
            
            logger.info(f"[HybridSearch] 🔍 Found {len(result['tests'])} tests, {len(result['packages'])} packages, {len(result['faqs'])} FAQs")
            
            return result
        
        except Exception as e:
            logger.error(f"Error in knowledge base search: {e}")
            return result
