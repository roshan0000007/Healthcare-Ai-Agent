"""
Dynamic Alias Engine - Extract and maintain service aliases from Excel/Database

PHASE 3 Implementation:
- Extract all test names, codes, descriptions from database
- Extract packages and service categories
- Generate dynamic aliases for each service
- Support English, Hindi, Hinglish variations
- Normalize and deduplicate
- Store in database with uniqueness constraints
- Provide fast lookup by any alias
"""

import logging
import re
from typing import Dict, List, Set, Optional, Tuple, Any
from dataclasses import dataclass
from datetime import datetime
import unicodedata

logger = logging.getLogger(__name__)


@dataclass
class ServiceAlias:
    """Represents a single alias for a service"""
    service_id: int
    service_type: str  # 'test' or 'package'
    official_name: str
    alias: str
    language: str  # 'en', 'hi', 'bn'
    alias_type: str  # 'code', 'short_form', 'synonym', 'abbreviation', 'variation', 'transliteration'
    confidence: float  # 0.0-1.0
    is_manual: bool  # True if manually approved, False if auto-generated


class DynamicAliasEngine:
    """
    Extracts, generates, and manages service aliases dynamically.
    
    Workflow:
    1. Load all tests and packages from database
    2. Extract existing names, codes, descriptions
    3. Generate aliases for each service
    4. Normalize and deduplicate
    5. Store back to test_aliases table
    6. Build in-memory lookup index for fast matching
    """
    
    # Common abbreviations and short forms
    COMMON_ABBREVIATIONS = {
        'Complete Blood Count': ['CBC', 'C.B.C', 'C B C', 'blood count', 'hemogram', 'complete hemogram'],
        'Liver Function Test': ['LFT', 'L.F.T', 'L F T', 'liver test', 'liver function'],
        'Kidney Function Test': ['KFT', 'K.F.T', 'K F T', 'kidney test', 'kidney function'],
        'Thyroid Profile': ['Thyroid', 'T3 T4', 'TSH', 'thyroid test', 'thyroid function'],
        'Blood Sugar': ['Sugar', 'glucose', 'fasting sugar', 'random sugar', 'blood glucose'],
        'Urine Routine': ['Urine', 'urine test', 'UA', 'U.A'],
        'Chest X-Ray': ['Chest X-Ray', 'CXR', 'C.X.R', 'chest xray', 'chest radiography'],
        'Ultrasound': ['USG', 'U.S.G', 'ultrasound', 'ultra sound', 'sonography'],
        'Lipid Profile': ['Lipid', 'cholesterol', 'lipid profile', 'lipid test'],
    }
    
    # Hindi/Devanagari common terms
    HINDI_TERMS = {
        'खून की जांच': ['blood test', 'ब्लड टेस्ट'],
        'सीबीसी': ['CBC', 'complete blood count', 'खून की पूरी जांच'],
        'शुगर की जांच': ['sugar test', 'glucose test', 'blood sugar'],
        'थायरायड': ['thyroid', 'thyroid test'],
        'एक्सरे': ['x-ray', 'xray', 'x ray'],
        'अल्ट्रासाउंड': ['ultrasound', 'usg', 'sonography'],
        'लिवर की जांच': ['liver test', 'LFT'],
    }
    
    # Phonetic variations for Indian languages
    PHONETIC_VARIATIONS = {
        'ja~ch': ['जांच', 'जाँच'],  # Test
        'blood': ['ब्लड', 'ब्लूड'],
        'test': ['टेस्ट', 'टेस्ट'],
    }
    
    @staticmethod
    def normalize_service_name(name: str) -> str:
        """Normalize service name for comparison"""
        if not name:
            return ""
        
        # Unicode normalization
        name = unicodedata.normalize('NFD', name)
        
        # Remove extra whitespace
        name = ' '.join(name.split())
        
        # Lowercase for consistency
        name = name.lower()
        
        return name.strip()
    
    @staticmethod
    def generate_code_aliases(code: str, service_name: str) -> List[Tuple[str, str, float]]:
        """
        Generate aliases from service code
        Returns: List of (alias, type, confidence)
        """
        aliases = []
        code = code.upper()
        
        # Code itself as alias
        aliases.append((code, 'code', 0.95))
        
        # Code with dots: CBC → C.B.C
        if len(code) <= 5:
            dotted = '.'.join(code)
            aliases.append((dotted, 'code_dotted', 0.90))
            
            # Code with spaces: CBC → C B C
            spaced = ' '.join(code)
            aliases.append((spaced, 'code_spaced', 0.85))
        
        # Lowercase code
        aliases.append((code.lower(), 'code_lower', 0.90))
        
        return aliases
    
    @staticmethod
    def generate_short_form_aliases(full_name: str) -> List[Tuple[str, str, float]]:
        """
        Generate short form aliases from full name
        Example: "Complete Blood Count" → "Complete", "Blood Count", "Blood", "Count"
        """
        aliases = []
        words = full_name.split()
        
        # Individual words
        for word in words:
            if len(word) > 2:  # Skip very short words
                aliases.append((word.lower(), 'short_form_word', 0.75))
        
        # First word
        if words:
            aliases.append((words[0].lower(), 'short_form_first', 0.70))
        
        # Last word
        if len(words) > 1:
            aliases.append((words[-1].lower(), 'short_form_last', 0.70))
        
        # First two words
        if len(words) >= 2:
            first_two = ' '.join(words[:2]).lower()
            aliases.append((first_two, 'short_form_prefix', 0.75))
        
        # First letter of each word (acronym)
        if len(words) > 1:
            acronym = ''.join([w[0] for w in words]).upper()
            aliases.append((acronym, 'acronym', 0.80))
        
        return aliases
    
    @staticmethod
    def generate_synonym_aliases(service_name: str, service_type: str) -> List[Tuple[str, str, float]]:
        """
        Generate synonym aliases based on common medical terminology
        """
        aliases = []
        name_lower = service_name.lower()
        
        # Test-specific synonyms
        synonym_map = {
            'complete blood count': [
                ('blood count', 'synonym', 0.85),
                ('hemogram', 'synonym', 0.85),
                ('FBC', 'abbreviation', 0.80),
                ('full blood count', 'synonym', 0.85),
            ],
            'liver function test': [
                ('liver profile', 'synonym', 0.85),
                ('liver enzymes', 'synonym', 0.80),
            ],
            'kidney function test': [
                ('kidney profile', 'synonym', 0.85),
                ('renal function', 'synonym', 0.80),
            ],
            'thyroid profile': [
                ('thyroid function test', 'synonym', 0.85),
            ],
            'blood glucose': [
                ('blood sugar', 'synonym', 0.90),
                ('fasting glucose', 'synonym', 0.85),
            ],
            'ultrasound': [
                ('sonography', 'synonym', 0.85),
                ('ultra sound', 'synonym', 0.80),
            ],
            'x-ray': [
                ('radiography', 'synonym', 0.85),
                ('radiograph', 'synonym', 0.80),
            ],
        }
        
        # Check if service name matches any key
        for key, synonyms in synonym_map.items():
            if key in name_lower:
                aliases.extend(synonyms)
                break
        
        return aliases
    
    @classmethod
    def generate_hindi_aliases(cls, english_name: str, service_code: str) -> List[Tuple[str, str, float]]:
        """
        Generate Hindi/Devanagari aliases
        """
        aliases = []
        name_lower = english_name.lower()
        
        # Direct Hindi term lookup
        for hindi_term, english_variants in cls.HINDI_TERMS.items():
            for variant in english_variants:
                if variant.lower() in name_lower:
                    aliases.append((hindi_term, 'hindi_synonym', 0.90))
                    break
        
        # Transliteration-based aliases (would use proper transliteration library in production)
        # For now, using simple mapping
        
        return aliases
    
    @classmethod
    def generate_hinglish_aliases(cls, english_name: str) -> List[Tuple[str, str, float]]:
        """
        Generate Hinglish (Hindi-English mixed) aliases
        """
        aliases = []
        
        # Common Hinglish patterns
        patterns = [
            ('ki test', 'test'),  # "CBC ki test" (CBC's test)
            ('ki janch', 'test'),  # "sugar ki janch" (sugar's checking)
            ('ka test', 'test'),
            ('ka check', 'test'),
        ]
        
        for pattern, type_name in patterns:
            alias = f"{english_name.lower()} {pattern}"
            aliases.append((alias, 'hinglish', 0.70))
        
        return aliases
    
    @classmethod
    def generate_all_aliases_for_service(
        cls,
        service_id: int,
        service_type: str,  # 'test' or 'package'
        official_name: str,
        code: str,
        description: Optional[str] = None,
        language: str = 'en'
    ) -> List[ServiceAlias]:
        """
        Generate comprehensive set of aliases for a single service
        
        Args:
            service_id: Database ID
            service_type: 'test' or 'package'
            official_name: Official name (e.g., "Complete Blood Count")
            code: Service code (e.g., "CBC")
            description: Optional description for synonym extraction
            language: Primary language ('en', 'hi', etc.)
        
        Returns:
            List of ServiceAlias objects
        """
        
        all_aliases = []
        
        # 1. Code-based aliases
        code_aliases = cls.generate_code_aliases(code, official_name)
        
        # 2. Short form aliases
        short_aliases = cls.generate_short_form_aliases(official_name)
        
        # 3. Synonym aliases
        synonym_aliases = cls.generate_synonym_aliases(official_name, service_type)
        
        # 4. Hindi aliases
        hindi_aliases = cls.generate_hindi_aliases(official_name, code)
        
        # 5. Hinglish aliases
        hinglish_aliases = cls.generate_hinglish_aliases(official_name)
        
        # Combine all
        all_raw = code_aliases + short_aliases + synonym_aliases + hindi_aliases + hinglish_aliases
        
        # Deduplicate and create ServiceAlias objects
        seen_aliases = set()
        for alias, alias_type, confidence in all_raw:
            alias_norm = cls.normalize_service_name(alias)
            
            # Skip duplicates and very short aliases
            if alias_norm in seen_aliases or len(alias_norm) < 2:
                continue
            
            seen_aliases.add(alias_norm)
            
            # Determine language from alias content
            if any(ord(c) >= 0x900 and ord(c) <= 0x97F for c in alias):
                alias_lang = 'hi'
            elif any(ord(c) >= 0x0980 and ord(c) <= 0x09FF for c in alias):
                alias_lang = 'bn'
            else:
                alias_lang = 'en'
            
            service_alias = ServiceAlias(
                service_id=service_id,
                service_type=service_type,
                official_name=official_name,
                alias=alias_norm,
                language=alias_lang,
                alias_type=alias_type,
                confidence=confidence,
                is_manual=False
            )
            
            all_aliases.append(service_alias)
        
        logger.info(f"[AliasEngine] Generated {len(all_aliases)} aliases for {official_name} ({code})")
        
        return all_aliases
    
    @classmethod
    def seed_aliases_from_database(cls, app: Any) -> Tuple[int, int]:
        """
        Load all tests and packages from database, generate aliases, and persist to database.
        
        Args:
            app: Flask application instance
        
        Returns:
            (total_services_processed, total_aliases_created)
        """
        from ..app import app as flask_app
        from ..models import db, Test, Package, TestAlias
        
        with flask_app.app_context():
            total_services = 0
            total_aliases = 0
            
            logger.info("[AliasEngine] 🌱 Starting dynamic alias seeding from database...")
            
            try:
                # Process all tests
                tests = Test.query.all()
                logger.info(f"[AliasEngine] Processing {len(tests)} tests...")
                
                for test in tests:
                    # Generate aliases for this test
                    aliases = cls.generate_all_aliases_for_service(
                        service_id=test.id,
                        service_type='test',
                        official_name=test.name_en,
                        code=test.code,
                        description=test.description_en,
                        language='en'
                    )
                    
                    # Also generate Hindi aliases if available
                    if test.name_hi:
                        hindi_aliases = cls.generate_all_aliases_for_service(
                            service_id=test.id,
                            service_type='test',
                            official_name=test.name_hi,
                            code=test.code,
                            language='hi'
                        )
                        aliases.extend(hindi_aliases)
                    
                    # Store in database (avoid duplicates)
                    for alias in aliases:
                        existing = TestAlias.query.filter_by(
                            test_id=alias.service_id,
                            alias=alias.alias,
                            lang=alias.language
                        ).first()
                        
                        if not existing:
                            test_alias_record = TestAlias(
                                test_id=alias.service_id,
                                alias=alias.alias,
                                lang=alias.language
                            )
                            db.session.add(test_alias_record)
                            total_aliases += 1
                    
                    total_services += 1
                
                # Process all packages (similar logic)
                packages = Package.query.all()
                logger.info(f"[AliasEngine] Processing {len(packages)} packages...")
                
                for package in packages:
                    # For packages, we'd need a similar alias table
                    # (not implemented in current schema, but structure shown above)
                    total_services += 1
                
                # Commit all changes
                db.session.commit()
                logger.info(f"[AliasEngine] ✅ Alias seeding complete!")
                logger.info(f"[AliasEngine]    ├─ Services processed: {total_services}")
                logger.info(f"[AliasEngine]    └─ Aliases created: {total_aliases}")
                
                return total_services, total_aliases
            
            except Exception as e:
                logger.error(f"[AliasEngine] ❌ Error during alias seeding: {str(e)}")
                db.session.rollback()
                return 0, 0
    
    @classmethod
    def lookup_service_by_alias(
        cls,
        alias: str,
        app: Any
    ) -> List[Tuple[int, str, str, float]]:
        """
        Fast lookup of service by alias (may return multiple matches)
        
        Args:
            alias: Alias to search for
            app: Flask application
        
        Returns:
            List of (service_id, service_name, service_code, confidence)
        """
        from ..models import db, Test, TestAlias
        
        with app.app_context():
            normalized = cls.normalize_service_name(alias)
            
            # Query test aliases
            matches = TestAlias.query.filter_by(alias=normalized).all()
            
            results = []
            for test_alias in matches:
                test = Test.query.get(test_alias.test_id)
                if test:
                    results.append((
                        test.id,
                        test.name_en,
                        test.code,
                        0.9  # Fixed confidence for now
                    ))
            
            return results


if __name__ == "__main__":
    # Test alias generation
    test_names = [
        ("Complete Blood Count", "CBC", "Complete Blood Count"),
        ("Liver Function Test", "LFT", "Liver Function Test"),
        ("Thyroid Profile", "Thyroid", "Thyroid Profile"),
        ("Blood Sugar", "FBS", "Fasting Blood Sugar"),
        ("Ultrasound", "USG", "Abdominal Ultrasound"),
    ]
    
    print("\n" + "="*80)
    print("DYNAMIC ALIAS ENGINE - SAMPLE GENERATION")
    print("="*80 + "\n")
    
    for name, code, desc in test_names:
        aliases = DynamicAliasEngine.generate_all_aliases_for_service(
            service_id=0,
            service_type='test',
            official_name=name,
            code=code,
            description=desc
        )
        
        print(f"Service: {name} ({code})")
        print(f"Generated {len(aliases)} aliases:")
        for alias in aliases:
            print(f"  • {alias.alias:<30} [{alias.alias_type:<20}] confidence: {alias.confidence:.2f} ({alias.language})")
        print()
