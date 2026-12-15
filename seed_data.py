"""
Data seeding script for Apollo Healthcare Blood Test Voice Agent
"""

from src.app import app, db
from src.models import Tenant, Test, TestAlias, TestRelation, Package, PackageItem, Slot, Patient
from datetime import datetime, timedelta
from decimal import Decimal
import json
import logging
import pandas as pd
import os

logger = logging.getLogger(__name__)

# Apollo Packages (from architecture document)
APOLLO_PACKAGES = [
    {
        'code': 'EXEC',
        'name': 'Apollo ProHealth Executive',
        'price': 9200,
        'recommended_en': 'General wellness',
        'recommended_hi': 'सामान्य स्वास्थ्य',
        'recommended_bn': 'সাধারণ সুস্থতা',
        'desc_en': 'Lipid profile, liver and thyroid tests, TMT, ECG, ultrasound, consultations',
        'desc_hi': 'लिपिड प्रोफाइल, यकृत और थायराइड परीक्षण, टीएमटी, ईसीजी, अल्ट्रासाउंड, परामर्श',
        'desc_bn': 'লিপিড প্রোফাইল, লিভার এবং থাইরয়েড পরীক্ষা, TMT, ECG, আল্ট্রাসাউন্ড, পরামর্শ',
        'min_age': 0,
        'max_age': 150,
        'items': [
            {'name_en': 'Lipid Profile', 'name_hi': 'लिपिड प्रोफाइल', 'name_bn': 'লিপিড প্রোফাইল', 'test_code': 'LIPID', 'type': 'blood'},
            {'name_en': 'Liver Function', 'name_hi': 'लिवर फंक्शन', 'name_bn': 'লিভার ফাংশন', 'test_code': 'LFT', 'type': 'blood'},
            {'name_en': 'Thyroid Profile', 'name_hi': 'थायराइड प्रोफाइल', 'name_bn': 'থাইরয়েড প্রোফাইল', 'test_code': 'TSH', 'type': 'blood'},
            {'name_en': 'TMT', 'name_hi': 'टीएमटी', 'name_bn': 'TMT', 'type': 'imaging'},
            {'name_en': 'ECG', 'name_hi': 'ईसीजी', 'name_bn': 'ECG', 'type': 'imaging'},
            {'name_en': 'Doctor Consultation', 'name_hi': 'डॉक्टर परामर्श', 'name_bn': 'ডাক্তার পরামর্শ', 'type': 'consult'},
        ]
    },
    {
        'code': 'SUPER',
        'name': 'Apollo ProHealth Super',
        'price': 7400,
        'recommended_en': 'Routine health screening',
        'recommended_hi': 'नियमित स्वास्थ्य जांच',
        'recommended_bn': 'নিয়মিত স্বাস্থ্য পরীক্ষা',
        'desc_en': 'CBC, blood sugar, HbA1c, kidney and liver tests, lipid profile, ECG, consults',
        'desc_hi': 'सीबीसी, रक्त शर्करा, एचबीए1सी, गुर्दे और यकृत परीक्षण, लिपिड प्रोफाइल, ईसीजी, परामर्श',
        'desc_bn': 'CBC, রক্ত শর্করা, HbA1c, কিডনি এবং লিভার পরীক্ষা, লিপিড প্রোফাইল, ECG, পরামর্শ',
        'min_age': 0,
        'max_age': 150,
        'items': [
            {'name_en': 'CBC', 'name_hi': 'सीबीसी', 'name_bn': 'CBC', 'test_code': 'CBC', 'type': 'blood'},
            {'name_en': 'Blood Sugar', 'name_hi': 'रक्त शर्करा', 'name_bn': 'রক্ত শর্করা', 'test_code': 'BS', 'type': 'blood'},
            {'name_en': 'HbA1c', 'name_hi': 'एचबीए1सी', 'name_bn': 'HbA1c', 'test_code': 'HBA1C', 'type': 'blood'},
            {'name_en': 'Kidney Function', 'name_hi': 'गुर्दे की कार्यक्षमता', 'name_bn': 'কিডনি ফাংশন', 'test_code': 'KFT', 'type': 'blood'},
            {'name_en': 'Liver Function', 'name_hi': 'लिवर फंक्शन', 'name_bn': 'লিভার ফাংশন', 'test_code': 'LFT', 'type': 'blood'},
            {'name_en': 'Lipid Profile', 'name_hi': 'लिपिड प्रोफाइल', 'name_bn': 'লিপিড প্রোফাইল', 'test_code': 'LIPID', 'type': 'blood'},
            {'name_en': 'ECG', 'name_hi': 'ईसीजी', 'name_bn': 'ECG', 'type': 'imaging'},
        ]
    },
    {
        'code': 'REGAL',
        'name': 'Apollo ProHealth Regal',
        'price': 15000,
        'recommended_en': 'Comprehensive health checkup',
        'recommended_hi': 'व्यापक स्वास्थ्य जांच',
        'recommended_bn': 'ব্যাপক স্বাস্थ্য পরীক্ষা',
        'desc_en': 'Comprehensive diagnostics plus eye, ENT, dental consults and cardiac stress echo',
        'desc_hi': 'व्यापक निदान प्लस नेत्र, ईएनटी, दंत परामर्श और कार्डिएक तनाव प्रतिध्वनि',
        'desc_bn': 'ব্যাপক ডায়াগনস্টিক্স প্লাস চোখ, ইএনটি, দন্ত পরামর্শ এবং কার্ডিয়াক স্ট্রেস ইকো',
        'min_age': 0,
        'max_age': 150,
        'items': []
    },
    {
        'code': 'HEART',
        'name': 'Apollo ProHealth Heart Program',
        'price': 7900,
        'recommended_en': 'Above 30 years, or symptoms',
        'recommended_hi': '30 साल से ऊपर, या लक्षण',
        'recommended_bn': '30 বছরের বেশি, বা লক্ষণ',
        'desc_en': 'Complete haemogram, HbA1c, blood sugar, lipid profile, kidney tests, urine, Trop-I, TSH, CRP, ECG, X-ray, echocardiogram, TMT',
        'desc_hi': 'पूर्ण हीमोग्राम, एचबीए1सी, रक्त शर्करा, लिपिड प्रोफाइल, गुर्दे की जांच, मूत्र, ट्रॉप-आई, टीएसएच, सीआरपी, ईसीजी, एक्स-रे, इकोकार्डियोग्राम, टीएमटी',
        'desc_bn': 'সম্পূর্ণ হিমোগ্রাম, HbA1c, রক্ত শর্করা, লিপিড প্রোফাইল, কিডনি পরীক্ষা, প্রস্রাব, Trop-I, TSH, CRP, ECG, X-ray, ইকোকার্ডিওগ্রাম, TMT',
        'min_age': 30,
        'max_age': 150,
        'items': []
    },
    {
        'code': 'CHILD',
        'name': 'Apollo Child Health Check',
        'price': 2800,
        'recommended_en': 'Age 4 to 16',
        'recommended_hi': '4 से 16 साल की उम्र',
        'recommended_bn': '4 থেকে 16 বছর বয়স',
        'desc_en': 'Comprehensive child health checkup',
        'desc_hi': 'व्यापक बाल स्वास्थ्य जांच',
        'desc_bn': 'ব্যাপক শিশু স্বাস্থ্য পরীক্ষা',
        'min_age': 4,
        'max_age': 16,
        'items': []
    }
]

# Blood Tests
TESTS = [
    {
        'code': 'CBC',
        'name_en': 'Complete Blood Count',
        'name_hi': 'पूर्ण रक्त गणना',
        'name_bn': 'সম্পূর্ণ রক্ত গণনা',
        'price': 350,
        'sample_type': 'Blood',
        'fasting_hours': 0,
        'prep_en': 'No special preparation needed',
        'prep_hi': 'कोई विशेष तैयारी की आवश्यकता नहीं',
        'prep_bn': 'কোনো বিশেষ প্রস্তুতির প্রয়োজন নেই',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('CBC', 'en'),
            ('सीबीसी', 'hi'),
            ('ব্লাড টেস্ট', 'bn'),
            ('blood count', 'en'),
        ]
    },
    {
        'code': 'TSH',
        'name_en': 'Thyroid Stimulating Hormone',
        'name_hi': 'थायराइड उत्तेजक हार्मोन',
        'name_bn': 'থাইরয়েড স্টিমুলেটিং হরমোন',
        'price': 400,
        'sample_type': 'Blood',
        'fasting_hours': 0,
        'prep_en': 'Early morning blood collection recommended',
        'prep_hi': 'सुबह जल्दी रक्त संग्रह की सिफारिश की जाती है',
        'prep_bn': 'সকালে তাড়াতাড়ি রক্ত সংগ্রহ সুপারিশ করা হয়',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('TSH', 'en'),
            ('थायराइड', 'hi'),
            ('thyroid', 'en'),
            ('थायराइड टेस्ट', 'hi'),
            ('থাইরয়েড', 'bn'),
        ]
    },
    {
        'code': 'BS',
        'name_en': 'Blood Sugar',
        'name_hi': 'रक्त शर्करा',
        'name_bn': 'রক্ত শর্করা',
        'price': 150,
        'sample_type': 'Blood',
        'fasting_hours': 8,
        'prep_en': '8-10 hours fasting required',
        'prep_hi': '8-10 घंटे का उपवास आवश्यक है',
        'prep_bn': '8-10 ঘন্টা উপবাস প্রয়োজন',
        'tat_hours': 12,
        'home_ok': True,
        'aliases': [
            ('blood sugar', 'en'),
            ('BS', 'en'),
            ('शर्करा', 'hi'),
            ('glucose', 'en'),
            ('blood glucose', 'en'),
            ('রক্ত শর্করা', 'bn'),
            ('sugar ki janch', 'hi'),
        ]
    },
    {
        'code': 'HBA1C',
        'name_en': 'Hemoglobin A1c',
        'name_hi': 'हीमोग्लोबिन A1c',
        'name_bn': 'হিমোগ্লোবিন A1c',
        'price': 300,
        'sample_type': 'Blood',
        'fasting_hours': 0,
        'prep_en': 'No fasting required',
        'prep_hi': 'उपवास की आवश्यकता नहीं',
        'prep_bn': 'উপবাসের প্রয়োজন নেই',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('HbA1c', 'en'),
            ('hemoglobin a1c', 'en'),
            ('diabetes test', 'en'),
        ]
    },
    {
        'code': 'LIPID',
        'name_en': 'Lipid Profile',
        'name_hi': 'लिपिड प्रोफाइल',
        'name_bn': 'লিপিড প্রোফাইল',
        'price': 400,
        'sample_type': 'Blood',
        'fasting_hours': 10,
        'prep_en': '10 hours fasting required',
        'prep_hi': '10 घंटे का उपवास आवश्यक है',
        'prep_bn': '10 ঘন্টা উপবাস প্রয়োজন',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('lipid', 'en'),
            ('cholesterol', 'en'),
            ('कोलेस्ट्रॉल', 'hi'),
        ]
    },
    {
        'code': 'KFT',
        'name_en': 'Kidney Function Test',
        'name_hi': 'गुर्दे की कार्यक्षमता परीक्षण',
        'name_bn': 'কিডনি ফাংশন টেস্ট',
        'price': 350,
        'sample_type': 'Blood',
        'fasting_hours': 0,
        'prep_en': 'No fasting required',
        'prep_hi': 'उपवास की आवश्यकता नहीं',
        'prep_bn': 'উপবাসের প্রয়োজন নেই',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('KFT', 'en'),
            ('kidney', 'en'),
            ('kidney function', 'en'),
        ]
    },
    {
        'code': 'LFT',
        'name_en': 'Liver Function Test',
        'name_hi': 'लिवर फंक्शन टेस्ट',
        'name_bn': 'লিভার ফাংশন টেস্ট',
        'price': 350,
        'sample_type': 'Blood',
        'fasting_hours': 0,
        'prep_en': 'No fasting required',
        'prep_hi': 'उपवास की आवश्यकता नहीं',
        'prep_bn': 'উপবাসের প্রয়োজন নেই',
        'tat_hours': 24,
        'home_ok': True,
        'aliases': [
            ('LFT', 'en'),
            ('liver', 'en'),
            ('liver function', 'en'),
        ]
    },
]

# Test Relations (which tests are normally booked together)
TEST_RELATIONS = [
    ('TSH', 'T3', 'thyroid_panel'),
    ('TSH', 'T4', 'thyroid_panel'),
    ('TSH', 'TPO', 'thyroid_panel'),
    ('BS', 'HBA1C', 'diabetes_panel'),
    ('BS', 'LIPID', 'cardiac_panel'),
]

# Demo Patients
DEMO_PATIENTS = [
    {'uhid': 'APL001', 'name': 'Rajesh Kumar', 'mobile': '+919876543210', 'age': 45, 'gender': 'M'},
    {'uhid': 'APL002', 'name': 'shubh Singh', 'mobile': '+919876543211', 'age': 35, 'gender': 'F'},
    {'uhid': 'APL003', 'name': 'Amit Patel', 'mobile': '+919876543212', 'age': 52, 'gender': 'M'},
    {'uhid': 'APL004', 'name': 'Sneha Sharma', 'mobile': '+919876543213', 'age': 28, 'gender': 'F'},
    {'uhid': 'APL005', 'name': 'Vikas Gupta', 'mobile': '+919876543214', 'age': 60, 'gender': 'M'},
]


def load_and_embed_excel_data(tenant_id: int) -> None:
    """
    Load data from Excel file and add to vector database with BGE-M3 embeddings
    Uses hybrid BM25 + BGE-M3 search for fast + accurate retrieval
    """
    
    excel_file = 'Healthcare_Voice_AI_RAG_Knowledge_Base.xlsx'
    
    if not os.path.exists(excel_file):
        logger.warning(f"⚠️  Excel file {excel_file} not found. Skipping Excel data seeding.")
        return
    
    logger.info("\n📊 Loading Excel Knowledge Base with BGE-M3 embeddings...")
    from src.vector_db import VectorDatabase
    
    try:
        # 1. Load Health Packages from Excel
        logger.info("📦 Processing Health Packages sheet (with BGE-M3)...")
        packages_df = pd.read_excel(excel_file, sheet_name='Health_Packages')
        
        for idx, row in packages_df.iterrows():
            package_id = row.get('package_id', f'PKG_{idx}')
            package_name = row.get('package_name', '')
            price = row.get('price_inr', 0)
            recommended_for = row.get('recommended_for', '')
            age_group = row.get('age_group', '')
            
            # English content
            included_tests_en = row.get('included_tests_en', '')
            prep_en = row.get('prep_instructions_en', '')
            rag_card_en = row.get('rag_card_text', '')
            keywords = row.get('keywords_aliases', '')
            
            # Hindi content
            included_tests_hi = row.get('included_tests_hi', '')
            prep_hi = row.get('prep_instructions_hi', '')
            
            # Bengali content
            included_tests_bn = row.get('included_tests_bn', '')
            prep_bn = row.get('prep_instructions_bn', '')
            
            # Create comprehensive embedding text for each language
            text_en = f"Package: {package_name}. Price: {price} INR. Recommended for: {recommended_for}. Age group: {age_group}. Included tests: {included_tests_en}. Preparation: {prep_en}. {rag_card_en}"
            text_hi = f"पैकेज: {package_name}. कीमत: {price} रुपये। किसके लिए अनुशंसित: {recommended_for}। आयु समूह: {age_group}। शामिल परीक्षण: {included_tests_hi}। तैयारी: {prep_hi}"
            text_bn = f"প্যাকেজ: {package_name}। মূল্য: {price} টাকা। জন্য সুপারিশ: {recommended_for}। বয়স গ্রুপ: {age_group}। অন্তর্ভুক্ত পরীক্ষা: {included_tests_bn}। প্রস্তুতি: {prep_bn}"
            
            # Add to vector DB in English
            VectorDatabase.add_package_document(
                package_id=package_id,
                package_code=package_name,
                name=package_name,
                description=text_en,
                language='en',
                tenant_id=tenant_id,
            )
            
            # Add to vector DB in Hindi
            VectorDatabase.add_package_document(
                package_id=package_id,
                package_code=package_name,
                name=package_name,
                description=text_hi,
                language='hi',
                tenant_id=tenant_id,
            )
            
            # Add to vector DB in Bengali
            VectorDatabase.add_package_document(
                package_id=package_id,
                package_code=package_name,
                name=package_name,
                description=text_bn,
                language='bn',
                tenant_id=tenant_id,
            )
        
        logger.info(f"✅ Embedded {len(packages_df)} health packages with BGE-M3")
        
        # 2. Load Individual Blood Tests from Excel
        logger.info("🩸 Processing Individual Blood Tests sheet (with BGE-M3)...")
        tests_df = pd.read_excel(excel_file, sheet_name='Individual_Blood_Tests')
        
        for idx, row in tests_df.iterrows():
            test_id = row.get('test_id', f'TEST_{idx}')
            test_name_en = row.get('test_name_en', '')
            category = row.get('category', '')
            price = row.get('price_inr', 0)
            fasting = row.get('fasting_required', 'No')
            home_collection = row.get('home_collection', 'Yes')
            tat = row.get('report_tat', '')
            aliases = row.get('aliases_multilingual', '')
            
            # English content
            spoken_summary_en = row.get('spoken_summary_en', '')
            rag_card_en = row.get('rag_card_text', '')
            
            # Hindi content
            spoken_summary_hi = row.get('spoken_summary_hi', '')
            
            # Bengali content
            spoken_summary_bn = row.get('spoken_summary_bn', '')
            
            # Create comprehensive embedding text for each language
            text_en = f"Test: {test_name_en}. Category: {category}. Price: {price} INR. Fasting: {fasting}. Home collection: {home_collection}. TAT: {tat}. Summary: {spoken_summary_en}. {rag_card_en}. Aliases: {aliases}"
            text_hi = f"परीक्षण: {test_name_en}। श्रेणी: {category}। कीमत: {price} रुपये। उपवास: {fasting}। होम कलेक्शन: {home_collection}। सारांश: {spoken_summary_hi}"
            text_bn = f"পরীক্ষা: {test_name_en}। বিভাগ: {category}। মূল্য: {price} টাকা। উপবাস: {fasting}। হোম সংগ্রহ: {home_collection}। সারাংশ: {spoken_summary_bn}"
            
            # Add to vector DB in English
            VectorDatabase.add_test_document(
                test_id=test_id,
                test_code=test_id,
                name=test_name_en,
                description=text_en,
                aliases=aliases.split(';') if isinstance(aliases, str) else [],
                language='en',
                tenant_id=tenant_id,
            )
            
            # Add to vector DB in Hindi
            VectorDatabase.add_test_document(
                test_id=test_id,
                test_code=test_id,
                name=test_name_en,
                description=text_hi,
                aliases=aliases.split(';') if isinstance(aliases, str) else [],
                language='hi',
                tenant_id=tenant_id,
            )
            
            # Add to vector DB in Bengali
            VectorDatabase.add_test_document(
                test_id=test_id,
                test_code=test_id,
                name=test_name_en,
                description=text_bn,
                aliases=aliases.split(';') if isinstance(aliases, str) else [],
                language='bn',
                tenant_id=tenant_id,
            )
        
        logger.info(f"✅ Embedded {len(tests_df)} blood tests with BGE-M3")
        
        # 3. Load FAQs and Rules from Operational_FAQs_and_Rules sheet
        logger.info("❓ Processing Operational FAQs and Rules sheet (with BGE-M3)...")
        faqs_df = pd.read_excel(excel_file, sheet_name='Operational_FAQs_and_Rules')
        
        for idx, row in faqs_df.iterrows():
            faq_id = row.get('faq_id', f'FAQ_{idx}')
            intent_tag = row.get('intent_tag', '')
            
            # English content
            question_en = row.get('question_en', '')
            answer_en = row.get('answer_en', '')
            
            # Hindi content
            question_hi = row.get('question_hi', '')
            answer_hi = row.get('answer_hi', '')
            
            # Bengali content
            question_bn = row.get('question_bn', '')
            answer_bn = row.get('answer_bn', '')
            
            # Create comprehensive embedding text for each language
            text_en = f"Q: {question_en} A: {answer_en} Category: {intent_tag}"
            text_hi = f"प्र: {question_hi} उ: {answer_hi}"
            text_bn = f"প्র: {question_bn} উ: {answer_bn}"
            
            # Add to vector DB in English
            collection_name = "faq"
            try:
                from src.vector_db import chroma_client
                collection = chroma_client.get_collection(collection_name)
                doc_id = f"excel_faq_{faq_id}_en"
                collection.add(
                    ids=[doc_id],
                    documents=[text_en],
                    metadatas=[{
                        'type': 'faq',
                        'faq_id': faq_id,
                        'intent_tag': intent_tag,
                        'language': 'en',
                        'tenant_id': tenant_id,
                        'source': 'excel',
                    }],
                )
            except Exception as e:
                logger.warning(f"Could not add English FAQ {faq_id}: {e}")
            
            # Add to vector DB in Hindi
            try:
                from src.vector_db import chroma_client
                collection = chroma_client.get_collection(collection_name)
                doc_id = f"excel_faq_{faq_id}_hi"
                collection.add(
                    ids=[doc_id],
                    documents=[text_hi],
                    metadatas=[{
                        'type': 'faq',
                        'faq_id': faq_id,
                        'intent_tag': intent_tag,
                        'language': 'hi',
                        'tenant_id': tenant_id,
                        'source': 'excel',
                    }],
                )
            except Exception as e:
                logger.warning(f"Could not add Hindi FAQ {faq_id}: {e}")
            
            # Add to vector DB in Bengali
            try:
                from src.vector_db import chroma_client
                collection = chroma_client.get_collection(collection_name)
                doc_id = f"excel_faq_{faq_id}_bn"
                collection.add(
                    ids=[doc_id],
                    documents=[text_bn],
                    metadatas=[{
                        'type': 'faq',
                        'faq_id': faq_id,
                        'intent_tag': intent_tag,
                        'language': 'bn',
                        'tenant_id': tenant_id,
                        'source': 'excel',
                    }],
                )
            except Exception as e:
                logger.warning(f"Could not add Bengali FAQ {faq_id}: {e}")
        
        logger.info(f"✅ Embedded {len(faqs_df)} FAQs with BGE-M3")
        
        logger.info("\n✨ Excel knowledge base successfully embedded with BGE-M3 + BM25 hybrid search!")
        
    except Exception as e:
        logger.error(f"❌ Error loading Excel data: {e}", exc_info=True)



    """Seed database with initial data"""
    
    with app.app_context():
        # Clear existing data
        db.drop_all()
        db.create_all()
        logger.info("✓ Database schema created")
        
        try:
            # 1. Create Apollo tenant
            apollo = Tenant(
                name='Apollo Healthcare Services',
                did='07971100726',  # 🔥 DNID for Apollo Hospital
                greeting_en='Welcome to Apollo Diagnostics. How can I help you today?',
                greeting_hi='अपोलो डायग्नोस्टिक्स में आपका स्वागत है। आज मैं आपकी कैसे मदद कर सकता हूँ?',
                greeting_bn='Apollo ডায়াগনস্টিক্সে স্বাগতম। আজ আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
                closing_en='Thank you for choosing Apollo. Your booking reference is {ref}. You will receive an SMS confirmation shortly.',
                closing_hi='अपोलो को चुनने के लिए धन्यवाद। आपका बुकिंग संदर्भ {ref} है।',
                closing_bn='Apollo বেছে নেওয়ার জন্য ধন্যবাদ। আপনার বুকিং রেফারেন্স {ref}।',
                voice_en='Meera',
                voice_hi='Meera',
                voice_bn='Nira',
                home_collection_json=json.dumps({'areas': ['Mumbai', 'Bangalore', 'Delhi']}),
                hours_json=json.dumps({'start': '8:00 AM', 'end': '8:00 PM'})
            )
            
            # 2. Create Suraksha tenant
            suraksha = Tenant(
                name='Suraksha Diagnostics',
                did='1800-567-8901',
                greeting_en='Welcome to Suraksha Diagnostics. How may I assist you?',
                greeting_hi='सुरक्षा डायग्नोस्टिक्स में आपका स्वागत है। मैं आपकी कैसे सहायता कर सकता हूँ?',
                greeting_bn='Suraksha ডায়াগনস্টিক্সে স্বাগতম। আমি আপনাকে কীভাবে সাহায্য করতে পারি?',
                closing_en='Thank you for choosing Suraksha. Your booking reference is {ref}.',
                closing_hi='सुरक्षा को चुनने के लिए धन्यवाद। आपका बुकिंग संदर्भ {ref} है।',
                closing_bn='Suraksha বেছে নেওয়ার জন্য ধন্যবাদ। আপনার বুকिंग রেফারেন্স {ref}।',
                voice_en='Veer',
                voice_hi='Veer',
                voice_bn='Neel',
                home_collection_json=json.dumps({'areas': ['Pune', 'Hyderabad']}),
                hours_json=json.dumps({'start': '7:00 AM', 'end': '9:00 PM'})
            )
            
            db.session.add(apollo)
            db.session.add(suraksha)
            db.session.commit()  # Explicitly commit after adding tenants
            
            logger.info("✓ Tenants created")
            
            # 3. Create tests for Apollo
            test_map = {}
            for test_data in TESTS:
                test = Test(
                    tenant_id=apollo.id,
                    code=test_data['code'],
                    name_en=test_data['name_en'],
                    name_hi=test_data['name_hi'],
                    name_bn=test_data['name_bn'],
                    price=Decimal(test_data['price']),
                    sample_type=test_data['sample_type'],
                    fasting_hours=test_data['fasting_hours'],
                    prep_en=test_data['prep_en'],
                    prep_hi=test_data['prep_hi'],
                    prep_bn=test_data['prep_bn'],
                    tat_hours=test_data['tat_hours'],
                    home_ok=test_data['home_ok'],
                )
                db.session.add(test)
                db.session.flush()
                test_map[test.code] = test.id
                
                # Add aliases
                for alias_text, alias_lang in test_data['aliases']:
                    alias = TestAlias(
                        test_id=test.id,
                        alias=alias_text,
                        lang=alias_lang
                    )
                    db.session.add(alias)
            
            db.session.commit()
            logger.info(f"✓ Created {len(TESTS)} tests with aliases")
            
            # 4. Create packages for Apollo
            for pkg_data in APOLLO_PACKAGES:
                package = Package(
                    tenant_id=apollo.id,
                    code=pkg_data['code'],
                    name=pkg_data['name'],
                    price=Decimal(pkg_data['price']),
                    recommended_en=pkg_data['recommended_en'],
                    recommended_hi=pkg_data['recommended_hi'],
                    recommended_bn=pkg_data['recommended_bn'],
                    desc_en=pkg_data['desc_en'],
                    desc_hi=pkg_data['desc_hi'],
                    desc_bn=pkg_data['desc_bn'],
                    min_age=pkg_data['min_age'],
                    max_age=pkg_data['max_age'],
                )
                db.session.add(package)
                db.session.flush()
                
                # Add package items
                for item_data in pkg_data.get('items', []):
                    item = PackageItem(
                        package_id=package.id,
                        item_name_en=item_data['name_en'],
                        item_name_hi=item_data['name_hi'],
                        item_name_bn=item_data['name_bn'],
                        test_id=test_map.get(item_data.get('test_code')),
                        item_type=item_data['type'],
                    )
                    db.session.add(item)
            
            db.session.commit()
            logger.info(f"✓ Created {len(APOLLO_PACKAGES)} packages")
            
            # 5. Create slots
            start_date = datetime.now().date()
            for i in range(14):  # 2 weeks of slots
                date = start_date + timedelta(days=i)
                for hour in range(8, 20, 2):  # 8 AM to 8 PM
                    for mode in ['center', 'home']:
                        slot = Slot(
                            tenant_id=apollo.id,
                            date=date,
                            start=f"{hour:02d}:00",
                            end=f"{hour+1:02d}:00",
                            mode=mode,
                            capacity=20,
                            booked=0,
                        )
                        db.session.add(slot)
            
            db.session.commit()
            logger.info("✓ Created slots")
            
            # 6. Create demo patients
            for patient_data in DEMO_PATIENTS:
                patient = Patient(
                    tenant_id=apollo.id,
                    uhid=patient_data['uhid'],
                    name=patient_data['name'],
                    mobile_e164=patient_data['mobile'],
                    age=patient_data['age'],
                    gender=patient_data['gender'],
                )
                db.session.add(patient)
            
            db.session.commit()
            logger.info(f"✓ Created {len(DEMO_PATIENTS)} demo patients")
            
            # 7. Initialize and seed vector database
            logger.info("\n🔍 Seeding Vector Database (Chroma)...")
            from src.vector_db import VectorDatabase
            
            # Initialize collections
            VectorDatabase.initialize_collections()
            logger.info("✓ ChromaDB collections initialized")
            
            # Add test documents in English
            for test_code, test_id in test_map.items():
                test_obj = Test.query.get(test_id)
                aliases = [alias.alias for alias in test_obj.aliases]
                
                VectorDatabase.add_test_document(
                    test_id=test_id,
                    test_code=test_code,
                    name=test_obj.name_en,
                    description=test_obj.prep_en,
                    aliases=aliases,
                    language='en',
                    tenant_id=apollo.id,
                )
                
                # Add Hindi version
                VectorDatabase.add_test_document(
                    test_id=test_id,
                    test_code=test_code,
                    name=test_obj.name_hi,
                    description=test_obj.prep_hi,
                    aliases=aliases,
                    language='hi',
                    tenant_id=apollo.id,
                )
                
                # Add Bengali version
                VectorDatabase.add_test_document(
                    test_id=test_id,
                    test_code=test_code,
                    name=test_obj.name_bn,
                    description=test_obj.prep_bn,
                    aliases=aliases,
                    language='bn',
                    tenant_id=apollo.id,
                )
            
            logger.info(f"✓ Added {len(TESTS) * 3} test documents to vector DB (English, Hindi, Bengali)")
            
            # Add package documents to vector DB
            packages = Package.query.filter_by(tenant_id=apollo.id).all()
            for package in packages:
                VectorDatabase.add_package_document(
                    package_id=package.id,
                    package_code=package.code,
                    name=package.name,
                    description=package.desc_en,
                    language='en',
                    tenant_id=apollo.id,
                )
                
                # Hindi version
                VectorDatabase.add_package_document(
                    package_id=package.id,
                    package_code=package.code,
                    name=package.name,
                    description=package.desc_hi,
                    language='hi',
                    tenant_id=apollo.id,
                )
                
                # Bengali version
                VectorDatabase.add_package_document(
                    package_id=package.id,
                    package_code=package.code,
                    name=package.name,
                    description=package.desc_bn,
                    language='bn',
                    tenant_id=apollo.id,
                )
            
            logger.info(f"✓ Added {len(packages) * 3} package documents to vector DB (English, Hindi, Bengali)")
            
            # Add FAQ and prep rules to vector DB
            VectorDatabase._add_faq_documents()
            VectorDatabase._add_prep_rules()
            VectorDatabase._add_intent_examples()
            VectorDatabase._add_safe_replies()
            
            # 🔥 NEW: Load and embed Excel knowledge base data
            logger.info("\n" + "="*80)
            load_and_embed_excel_data(apollo.id)
            logger.info("="*80)
            
            logger.info("\n✓ Database seeding completed successfully!")
            logger.info("\nSample credentials:")
            logger.info("- Apollo DID: 1800-123-4567")
            logger.info("- Suraksha DID: 1800-567-8901")
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error seeding database: {e}", exc_info=True)
            raise


if __name__ == '__main__':
    seed_database()
