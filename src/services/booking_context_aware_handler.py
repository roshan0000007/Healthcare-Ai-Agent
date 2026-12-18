"""
🔥 PHASE 8: Booking Context-Aware Query Handler
Optimized for <50ms end-to-end latency (detect + retrieve + respond)
"""

import logging
import re
from typing import Dict, Any, Optional, Tuple
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class BookingQuery:
    """Represents a booking-related query from customer"""
    query_type: str  # 'date', 'time', 'service', 'collection', 'booking_full'
    confidence: float  # 0-1
    intent: str  # What they're asking for
    language: str  # Language detected


class BookingContextAwareHandler:
    """
    🔥 PHASE 8: Ultra-fast query detection and context retrieval
    
    Optimizations:
    1. Pre-compiled regex patterns (cached)
    2. Early exit on first match
    3. Direct context access (no serialization)
    4. Minimal string operations
    5. Single-pass keyword matching
    
    Target latency: <50ms (detect + retrieve + format response)
    """
    
    # Pre-compiled patterns for faster matching (compiled once at module load)
    BOOKING_QUERY_PATTERNS = {
        'en': {
            'date': re.compile(r'\b(when|date|appointment|my.*date|confirm.*date|what date|which date|when.*appointment)\b', re.IGNORECASE),
            'time': re.compile(r'\b(what.*time|my.*time|confirm.*time|appointment.*time|slot|when.*should|arrival.*time)\b', re.IGNORECASE),
            'service': re.compile(r'\b(what.*test|what.*service|which.*test|what.*did.*i.*select|my.*test|my.*service|booked.*for)\b', re.IGNORECASE),
            'collection': re.compile(r'\b(home.*or.*center|collection.*mode|where.*collection|home.*collection|center.*collection|will.*home|where.*collect)\b', re.IGNORECASE),
            'booking_full': re.compile(r'\b(confirm.*booking|confirm.*all|repeat.*booking|tell.*everything|my.*full.*booking|whole.*booking|booking.*details)\b', re.IGNORECASE),
        },
        'hi': {
            'date': re.compile(r'(तारीख|दिन|कब|मेरी|अपॉइंटमेंट|तारीख.*क्या|कब.*आना|दिन.*कौन)', re.IGNORECASE),
            'time': re.compile(r'(समय|कौन.*समय|मेरा.*समय|स्लॉट|कब.*आऊ|आने.*समय|निर्धारित.*समय)', re.IGNORECASE),
            'service': re.compile(r'(कौन.*टेस्ट|कौन.*सेवा|कौन.*पैकेज|मैंने.*चुना|मेरा.*टेस्ट|टेस्ट.*क्या)', re.IGNORECASE),
            'collection': re.compile(r'(घर.*या.*सेंटर|संग्रह.*कैसे|घर.*पर.*आएंगे|सेंटर.*जाऊ|कहां.*जाऊ)', re.IGNORECASE),
            'booking_full': re.compile(r'(सभी.*जानकारी|पूरी.*बुकिंग|मेरी.*पूरी.*बुकिंग|बुकिंग.*विवरण)', re.IGNORECASE),
        },
        'bn': {
            'date': re.compile(r'(তারিখ|দিন|কখন|আমার|অ্যাপয়েন্টমেন্ট|তারিখ.*কী|কখন.*আসব)', re.IGNORECASE),
            'time': re.compile(r'(সময়|কোন.*সময়|আমার.*সময়|স্লট|কখন.*আসব|সময়.*বলুন)', re.IGNORECASE),
            'service': re.compile(r'(কোন.*টেস্ট|কোন.*সেবা|কোন.*প্যাকেজ|আমি.*বেছে|আমার.*টেস্ট|টেस্ট.*কী)', re.IGNORECASE),
            'collection': re.compile(r'(বাড়ি.*বা.*কেন্দ্র|সংগ্রহ.*কীভাবে|বাড়িতে.*আসবে|কেন্দ্রে.*যাব)', re.IGNORECASE),
            'booking_full': re.compile(r'(সব.*তথ্য|পূর্ণ.*বুকিং|সবকিছু.*আবার|বুকিং.*বিবরণ)', re.IGNORECASE),
        }
    }
    
    @staticmethod
    def detect_booking_query(caller_input: str, language: str = 'en') -> Optional[BookingQuery]:
        """
        Ultra-fast booking query detection (< 10ms)
        
        Optimizations:
        1. Single pass through patterns
        2. Early exit on first match
        3. No string copying
        4. Pre-compiled regex
        
        Args:
            caller_input: Customer's spoken input
            language: Language (en/hi/bn)
        
        Returns:
            BookingQuery if detected, None otherwise
        """
        try:
            patterns = BookingContextAwareHandler.BOOKING_QUERY_PATTERNS.get(
                language, 
                BookingContextAwareHandler.BOOKING_QUERY_PATTERNS['en']
            )
            
            # Single pass - early exit on first match
            for query_type, pattern in patterns.items():
                if pattern.search(caller_input):
                    logger.debug(f"[BookingContextAwareHandler] Query detected: {query_type}")
                    return BookingQuery(
                        query_type=query_type,
                        confidence=0.95,  # High confidence for regex match
                        intent=caller_input,
                        language=language
                    )
            
            return None
        
        except Exception as e:
            logger.error(f"[BookingContextAwareHandler] Error detecting query: {e}")
            return None
    
    @staticmethod
    def handle_booking_query(query: BookingQuery, booking_context: 'BookingSessionContext') -> Optional[str]:
        """
        Ultra-fast context-based response generation (< 30ms)
        
        Direct context access - no serialization, no copying
        
        Args:
            query: Detected booking query
            booking_context: BookingSessionContext instance
        
        Returns:
            Response string from context, or None if data missing
        """
        try:
            from .booking_confirmation_message_generator import BookingConfirmationMessageGenerator
            
            # Direct context access (< 1ms per access)
            if query.query_type == 'date':
                appointment_date = booking_context.get_appointment_date()
                if not appointment_date:
                    return None
                
                # Format and return (< 20ms)
                return BookingConfirmationMessageGenerator.format_date_response(
                    appointment_date, query.language
                )
            
            elif query.query_type == 'time':
                appointment_time = booking_context.get_appointment_time()
                if not appointment_time:
                    return None
                
                return BookingConfirmationMessageGenerator.format_time_response(
                    appointment_time, query.language
                )
            
            elif query.query_type == 'service':
                service_name = booking_context.get_service_name()
                service_price = booking_context.get_service_price()
                if not service_name:
                    return None
                
                return BookingConfirmationMessageGenerator.format_service_response(
                    service_name, service_price, query.language
                )
            
            elif query.query_type == 'collection':
                collection_mode = booking_context.get_collection_mode()
                if not collection_mode:
                    return None
                
                return BookingConfirmationMessageGenerator.format_collection_response(
                    collection_mode, query.language
                )
            
            elif query.query_type == 'booking_full':
                # Full summary - retrieve all details at once (< 5ms)
                return BookingConfirmationMessageGenerator.format_booking_summary(
                    booking_context.get_all_details(), query.language
                )
            
            return None
        
        except Exception as e:
            logger.error(f"[BookingContextAwareHandler] Error handling query: {e}")
            return None
    
    @staticmethod
    def should_intercept(caller_input: str, language: str = 'en') -> bool:
        """
        Quick boolean check - should we intercept this as booking query?
        Ultra-fast: < 5ms
        """
        query = BookingContextAwareHandler.detect_booking_query(caller_input, language)
        return query is not None


# Convenience functions
def is_booking_query(caller_input: str, language: str = 'en') -> bool:
    """Check if input is booking query - < 10ms"""
    return BookingContextAwareHandler.should_intercept(caller_input, language)


def get_booking_query_response(caller_input: str, booking_context: Any, language: str = 'en') -> Optional[str]:
    """Get context-aware response - < 50ms total"""
    query = BookingContextAwareHandler.detect_booking_query(caller_input, language)
    if query:
        return BookingContextAwareHandler.handle_booking_query(query, booking_context)
    return None
