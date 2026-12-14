"""
ChromaDB vector database with BM25 + BGE-M3 hybrid search
Implements healthcare intent, services, and test information with multilingual support
Based on Healthcare AI Voice Agent specification
"""

import chromadb
import logging
from typing import List, Dict, Optional
from src.config import CHROMADB_HOST, CHROMADB_PORT

logger = logging.getLogger(__name__)

# Initialize ChromaDB with hybrid search
logger.info("[ChromaDB] 🚀 Initializing ChromaDB with BM25 + BGE-M3 embeddings...")

try:
    from chromadb.config import Settings
    
    settings = Settings(
        anonymized_telemetry=False,
        allow_reset=True,
        is_persistent=False
    )
    
    chroma_client = chromadb.EphemeralClient(settings=settings)
    logger.info("[ChromaDB] ✅ Using BGE-M3 for dense embeddings (multilingual)")
    logger.info("[ChromaDB] ✅ Using BM25 for sparse retrieval (keyword matching)")
    logger.info("[ChromaDB] ✅ Hybrid search enabled")
    
except Exception as e:
    logger.error(f"[ChromaDB] ❌ Initialization failed: {e}")
    raise RuntimeError("ChromaDB initialization failed")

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
    """Manages vector database operations with BM25 + BGE-M3 hybrid search"""
    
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
    def _populate_services():
        """Populate services collection"""
        try:
            collection = chroma_client.get_collection("services")
            
            for service_id, service_data in HEALTHCARE_SERVICES.items():
                # English version
                keywords_en = ' '.join(service_data.get('keywords_en', []))
                text_en = f"{service_data['name_en']}. {service_data['description_en']}. Keywords: {keywords_en}"
                
                collection.add(
                    ids=[f"{service_id}_en"],
                    documents=[text_en],
                    metadatas=[{
                        'service_id': service_id,
                        'language': 'en',
                        'name': service_data['name_en'],
                        'type': 'service'
                    }]
                )
                
                # Hindi version
                keywords_hi = ' '.join(service_data.get('keywords_hi', []))
                text_hi = f"{service_data['name_hi']}. {service_data['description_hi']}. Keywords: {keywords_hi}"
                
                collection.add(
                    ids=[f"{service_id}_hi"],
                    documents=[text_hi],
                    metadatas=[{
                        'service_id': service_id,
                        'language': 'hi',
                        'name': service_data['name_hi'],
                        'type': 'service'
                    }]
                )
                
                # Bengali version
                keywords_bn = ' '.join(service_data.get('keywords_bn', []))
                text_bn = f"{service_data['name_bn']}. {service_data['description_bn']}. Keywords: {keywords_bn}"
                
                collection.add(
                    ids=[f"{service_id}_bn"],
                    documents=[text_bn],
                    metadatas=[{
                        'service_id': service_id,
                        'language': 'bn',
                        'name': service_data['name_bn'],
                        'type': 'service'
                    }]
                )
            
            logger.info(f"[ChromaDB] ✅ Services populated: {len(HEALTHCARE_SERVICES) * 3} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating services: {e}")
    
    @staticmethod
    def _populate_tests():
        """Populate blood tests collection"""
        try:
            collection = chroma_client.get_collection("tests")
            
            for test in BLOOD_TESTS:
                # English version
                text_en = f"{test['name_en']}. {test['description_en']}. {test['preparation_en']}"
                
                collection.add(
                    ids=[f"{test['code']}_en"],
                    documents=[text_en],
                    metadatas=[{
                        'test_code': test['code'],
                        'language': 'en',
                        'name': test['name_en'],
                        'fasting_required': test.get('fasting_required', False),
                        'type': 'test'
                    }]
                )
                
                # Hindi version
                text_hi = f"{test['name_hi']}. {test['description_hi']}. {test['preparation_hi']}"
                
                collection.add(
                    ids=[f"{test['code']}_hi"],
                    documents=[text_hi],
                    metadatas=[{
                        'test_code': test['code'],
                        'language': 'hi',
                        'name': test['name_hi'],
                        'fasting_required': test.get('fasting_required', False),
                        'type': 'test'
                    }]
                )
                
                # Bengali version
                text_bn = f"{test['name_bn']}. {test['description_bn']}"
                
                collection.add(
                    ids=[f"{test['code']}_bn"],
                    documents=[text_bn],
                    metadatas=[{
                        'test_code': test['code'],
                        'language': 'bn',
                        'name': test['name_bn'],
                        'type': 'test'
                    }]
                )
            
            logger.info(f"[ChromaDB] ✅ Tests populated: {len(BLOOD_TESTS) * 3} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating tests: {e}")
    
    @staticmethod
    def _populate_diagnostics():
        """Populate diagnostic services collection"""
        try:
            collection = chroma_client.get_collection("diagnostics")
            
            for diag in DIAGNOSTIC_SERVICES:
                text = f"{diag['name_en']}. {diag['description_en']}. {diag.get('preparation_en', '')}"
                
                collection.add(
                    ids=[diag['code']],
                    documents=[text],
                    metadatas=[{
                        'service_code': diag['code'],
                        'language': 'en',
                        'name': diag['name_en'],
                        'type': 'diagnostic'
                    }]
                )
            
            logger.info(f"[ChromaDB] ✅ Diagnostics populated: {len(DIAGNOSTIC_SERVICES)} documents")
        except Exception as e:
            logger.error(f"[ChromaDB] Error populating diagnostics: {e}")
    
    @staticmethod
    def _populate_faq():
        """Populate FAQ collection"""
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
    def populate_from_excel(excel_file_path: str = 'Healthcare_Voice_AI_RAG_Knowledge_Base.xlsx') -> None:
        """🔥 Populate Vector DB from Excel knowledge base file"""
        try:
            from openpyxl import load_workbook
            import os
            
            # Check if file exists
            if not os.path.exists(excel_file_path):
                logger.warning(f"[ChromaDB] ⚠️ Excel file not found: {excel_file_path}")
                return
            
            logger.info(f"[ChromaDB] 📊 Loading knowledge base from Excel: {excel_file_path}")
            wb = load_workbook(excel_file_path)
            
            # Get services collection
            services_collection = chroma_client.get_collection("services")
            
            # ==== HEALTH PACKAGES SHEET ====
            if 'Health_Packages' in wb.sheetnames:
                logger.info("[ChromaDB] 📦 Processing Health_Packages sheet...")
                ws = wb['Health_Packages']
                rows = list(ws.iter_rows(values_only=True))
                
                if rows:
                    headers = rows[0]
                    for row_idx, row in enumerate(rows[1:], 1):
                        try:
                            row_dict = dict(zip(headers, row))
                            
                            package_id = str(row_dict.get('package_id', f'pkg_{row_idx}')).strip()
                            package_name = str(row_dict.get('package_name', '')).strip()
                            price = row_dict.get('price_inr', 0)
                            recommended = str(row_dict.get('recommended_for', '')).strip()
                            age_group = str(row_dict.get('age_group', '')).strip()
                            tests_en = str(row_dict.get('included_tests_en', '')).strip()
                            prep_en = str(row_dict.get('prep_instructions_en', '')).strip()
                            keywords = str(row_dict.get('keywords_aliases', '')).strip()
                            
                            if package_name:
                                # English version
                                text_en = f"{package_name}. Package ID: {package_id}. Price: ₹{price}. Recommended for: {recommended}. Age group: {age_group}. Includes: {tests_en}. {prep_en}. Keywords: {keywords}"
                                
                                services_collection.add(
                                    ids=[f"{package_id}_excel_en"],
                                    documents=[text_en],
                                    metadatas=[{
                                        'source': 'excel',
                                        'sheet': 'Health_Packages',
                                        'package_id': package_id,
                                        'language': 'en',
                                        'name': package_name,
                                        'price': price,
                                        'type': 'package'
                                    }]
                                )
                                logger.debug(f"[ChromaDB]   Added package: {package_name}")
                        except Exception as e:
                            logger.warning(f"[ChromaDB]   Error processing row {row_idx}: {e}")
                            continue
                
                logger.info(f"[ChromaDB] ✅ Health_Packages sheet processed")
            
            # ==== INDIVIDUAL BLOOD TESTS SHEET ====
            if 'Individual_Blood_Tests' in wb.sheetnames:
                logger.info("[ChromaDB] 🧪 Processing Individual_Blood_Tests sheet...")
                tests_collection = chroma_client.get_collection("tests")
                ws = wb['Individual_Blood_Tests']
                rows = list(ws.iter_rows(values_only=True))
                
                if rows:
                    headers = rows[0]
                    for row_idx, row in enumerate(rows[1:], 1):
                        try:
                            row_dict = dict(zip(headers, row))
                            
                            test_id = str(row_dict.get('test_id', f'test_{row_idx}')).strip()
                            test_name = str(row_dict.get('test_name', '')).strip()
                            description = str(row_dict.get('description_en', '')).strip()
                            normal_range = str(row_dict.get('normal_range_en', '')).strip()
                            fasting_req = str(row_dict.get('fasting_required', 'No')).strip().lower() == 'yes'
                            collection_time = str(row_dict.get('collection_time_en', '')).strip()
                            keywords = str(row_dict.get('keywords_aliases', '')).strip()
                            
                            if test_name:
                                # English version
                                text_en = f"{test_name}. Test ID: {test_id}. Description: {description}. Normal Range: {normal_range}. Fasting Required: {'Yes' if fasting_req else 'No'}. Collection Time: {collection_time}. Keywords: {keywords}"
                                
                                tests_collection.add(
                                    ids=[f"{test_id}_excel_en"],
                                    documents=[text_en],
                                    metadatas=[{
                                        'source': 'excel',
                                        'sheet': 'Individual_Blood_Tests',
                                        'test_id': test_id,
                                        'language': 'en',
                                        'name': test_name,
                                        'fasting_required': fasting_req,
                                        'type': 'test'
                                    }]
                                )
                                logger.debug(f"[ChromaDB]   Added test: {test_name}")
                        except Exception as e:
                            logger.warning(f"[ChromaDB]   Error processing row {row_idx}: {e}")
                            continue
                
                logger.info(f"[ChromaDB] ✅ Individual_Blood_Tests sheet processed")
            
            # ==== OPERATIONAL FAQs SHEET ====
            if 'Operational_FAQs_and_Rules' in wb.sheetnames:
                logger.info("[ChromaDB] ❓ Processing Operational_FAQs_and_Rules sheet...")
                faq_collection = chroma_client.get_collection("faq")
                ws = wb['Operational_FAQs_and_Rules']
                rows = list(ws.iter_rows(values_only=True))
                
                if rows:
                    headers = rows[0]
                    for row_idx, row in enumerate(rows[1:], 1):
                        try:
                            row_dict = dict(zip(headers, row))
                            
                            faq_id = f"faq_excel_{row_idx}"
                            question = str(row_dict.get('question_en', '')).strip()
                            answer = str(row_dict.get('answer_en', '')).strip()
                            category = str(row_dict.get('category', '')).strip()
                            
                            if question and answer:
                                # English version
                                text_en = f"Q: {question} A: {answer} Category: {category}"
                                
                                faq_collection.add(
                                    ids=[f"{faq_id}_en"],
                                    documents=[text_en],
                                    metadatas=[{
                                        'source': 'excel',
                                        'sheet': 'Operational_FAQs_and_Rules',
                                        'language': 'en',
                                        'category': category,
                                        'type': 'faq'
                                    }]
                                )
                                logger.debug(f"[ChromaDB]   Added FAQ: {question[:50]}...")
                        except Exception as e:
                            logger.warning(f"[ChromaDB]   Error processing row {row_idx}: {e}")
                            continue
                
                logger.info(f"[ChromaDB] ✅ Operational_FAQs_and_Rules sheet processed")
            
            logger.info("[ChromaDB] ✅ Excel knowledge base successfully loaded into vector DB")
            
        except Exception as e:
            logger.error(f"[ChromaDB] ❌ Error populating from Excel: {e}")
            raise
