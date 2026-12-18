"""
Conversation History Service
Handles saving and retrieving conversation data with NLP analysis
"""

import json
import logging
from datetime import datetime
from uuid import uuid4
from sqlalchemy import desc, and_
from src.models import db, ConversationHistory

logger = logging.getLogger(__name__)


class ConversationService:
    """Service for managing conversation history"""
    
    @staticmethod
    def save_conversation(
        dnid: str,
        userid: int,
        campid: int,
        caller_number: str,
        conversation_text: str,
        call_id: str = None,
        call_duration: int = 0,
        call_arrived_time: datetime = None,
        call_start_time: datetime = None,
        call_end_time: datetime = None,
        detected_intent: str = None,
        detected_language: str = 'en',
        intent_confidence: float = 0.0,
        sentiment: str = None,
        extracted_slots: dict = None,
        key_intents: list = None,
        customer_name: str = None,
        customer_company: str = None,
        customer_phone: str = None,
        customer_email: str = None,
        product_of_interest: str = None,
        priority: str = None,
        total_turns: int = 0,
        total_customer_messages: int = 0,
        total_shubh_messages: int = 0,
        dominant_sentiment: str = None,
        action_required: str = None,
        transfer_timestamp: datetime = None,
        speaker: str = None,
    ):
        """
        Save conversation history to database
        
        Returns:
            ConversationHistory: Saved record or None if error
        """
        try:
            # 🔥 DEBUG LOGGING
            logger.info(f"[ConvService] 🔥 SAVE_CONVERSATION CALLED")
            logger.info(f"[ConvService]    call_id: {call_id}")
            logger.info(f"[ConvService]    conversation_text length: {len(conversation_text) if conversation_text else 0}")
            logger.info(f"[ConvService]    total_turns: {total_turns}")
            logger.info(f"[ConvService]    total_customer_messages: {total_customer_messages}")
            logger.info(f"[ConvService]    total_shubh_messages: {total_shubh_messages}")
            logger.info(f"[ConvService]    detected_intent: {detected_intent}")
            logger.info(f"[ConvService]    detected_language: {detected_language}")
            logger.info(f"[ConvService]    customer_name: {customer_name}")
            logger.info(f"[ConvService]    customer_phone: {customer_phone}")
            
            # 🔥 FIX: Ensure extracted_slots is JSON string
            extracted_slots_str = extracted_slots
            if isinstance(extracted_slots, dict):
                extracted_slots_str = json.dumps(extracted_slots) if extracted_slots else "{}"
            elif not extracted_slots_str:
                extracted_slots_str = "{}"
            
            # 🔥 FIX: Ensure key_intents is JSON string
            key_intents_str = key_intents
            if isinstance(key_intents, list):
                key_intents_str = json.dumps(key_intents) if key_intents else "[]"
            elif not key_intents_str:
                key_intents_str = "[]"
            
            # 🔥 FIX: Detect booking intent from conversation
            if not detected_intent or detected_intent == "general_query":
                # Check if booking mentioned in conversation
                booking_keywords = ["book", "booking", "appointment", "test", "thyroid", "blood", "slot", "collection", "schedule", "reserve", "medical"]
                if conversation_text and any(word in conversation_text.lower() for word in booking_keywords):
                    detected_intent = "booking_inquiry"
                    intent_confidence = 0.90
                    logger.info(f"[ConvService] 🔥 DETECTED BOOKING INTENT FROM CONVERSATION")
                    logger.info(f"[ConvService]    Confidence: {intent_confidence}")
                
                # Further refine if appointment date or slot is mentioned
                if any(phrase in conversation_text.lower() for phrase in ["tomorrow", "today", "next", "schedule", "date", "time"]):
                    detected_intent = "appointment_booking"
                    intent_confidence = 0.95
                    logger.info(f"[ConvService] 🔥 REFINED TO APPOINTMENT_BOOKING INTENT (date/time mentioned)")
            
            # 🔥 FIX: Extract customer name from conversation if not provided
            if not customer_name and conversation_text:
                # Look for patterns like "Thank you, X" or "my name is X" or extracted from conversation
                import re
                
                # Pattern 1: "Thank you, X" - most reliable from assistant response
                match = re.search(r'Thank you,?\s+(\w+)', conversation_text, re.IGNORECASE)
                if match:
                    customer_name = match.group(1).capitalize()
                    logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from Thank you): {customer_name}")
                else:
                    # Pattern 2: "my name is X"
                    match = re.search(r'my name is\s+(\w+)', conversation_text, re.IGNORECASE)
                    if match:
                        customer_name = match.group(1).capitalize()
                        logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from my name is): {customer_name}")
                    else:
                        # Pattern 3: "i'm X" or "i am X"
                        match = re.search(r"i'?m\s+(\w+)|i am\s+(\w+)", conversation_text, re.IGNORECASE)
                        if match:
                            customer_name = (match.group(1) or match.group(2)).capitalize()
                            logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from i'm/i am): {customer_name}")
                        else:
                            # Pattern 4: "call me X"
                            match = re.search(r'call me\s+(\w+)', conversation_text, re.IGNORECASE)
                            if match:
                                customer_name = match.group(1).capitalize()
                                logger.info(f"[ConvService] 🔥 EXTRACTED CUSTOMER NAME (from call me): {customer_name}")
            
            # 🔥 BEFORE INSERT LOGGING
            logger.info(f"[ConvService] 🔧 Creating ConversationHistory record...")
            
            # Create record without tenant_id (not in schema)
            record = ConversationHistory(
                uuid=str(uuid4()),
                dnid=dnid,
                userid=userid,
                campid=campid,
                caller_number=caller_number,
                call_id=call_id,
                conversation_text=conversation_text,
                call_duration=call_duration,
                call_arrived_time=call_arrived_time or datetime.utcnow(),
                call_start_time=call_start_time,
                call_end_time=call_end_time,
                detected_intent=detected_intent,
                detected_language=detected_language,
                intent_confidence=intent_confidence,
                sentiment=sentiment,
                extracted_slots=extracted_slots_str,
                key_intents=key_intents_str,
                customer_name=customer_name,
                customer_company=customer_company,
                customer_phone=customer_phone,
                customer_email=customer_email,
                product_of_interest=product_of_interest,
                priority=priority,
                total_turns=total_turns,
                total_customer_messages=total_customer_messages,
                total_shubh_messages=total_shubh_messages,
                dominant_sentiment=dominant_sentiment,
                action_required=action_required,
                transfer_timestamp=transfer_timestamp,
                speaker=speaker,
            )
            
            # 🔥 DEBUG: Log record before commit
            logger.info(f"[ConvService] 📝 Record created with uuid: {record.uuid}")
            logger.info(f"[ConvService] 💾 Adding to session...")
            
            # Save to database
            db.session.add(record)
            
            logger.info(f"[ConvService] 📤 Committing to database...")
            db.session.commit()
            
            # 🔥 SUCCESS LOGGING
            logger.info(f"[ConvService] ✅ CONVERSATION SAVED SUCCESSFULLY")
            logger.info(f"[ConvService]    UUID: {record.uuid}")
            logger.info(f"[ConvService]    DB ID: {record.id}")
            logger.info(f"[ConvService]    Call ID: {call_id}")
            logger.info(f"[ConvService]    Text: {len(conversation_text)} chars")
            logger.info(f"[ConvService]    Turns: {total_turns}")
            logger.info(f"[ConvService]    Intent: {record.detected_intent}")
            logger.info(f"[ConvService]    Customer: {record.customer_name}")
            
            return record
            
        except Exception as e:
            logger.error(f"[ConvService] ❌ ERROR SAVING CONVERSATION")
            logger.error(f"[ConvService]    Exception: {str(e)}")
            logger.error(f"[ConvService]    Type: {type(e).__name__}")
            logger.error(f"[ConvService]    Call ID: {call_id}")
            logger.error(f"[ConvService]    Text length: {len(conversation_text) if conversation_text else 0}")
            
            import traceback
            logger.error(f"[ConvService]    Traceback:\n{traceback.format_exc()}")
            
            try:
                db.session.rollback()
                logger.info(f"[ConvService] 🔄 Session rolled back")
            except:
                pass
            
            return None
    
    @staticmethod
    def get_by_call_id(call_id: str) -> ConversationHistory:
        """Get conversation by call_id"""
        try:
            return ConversationHistory.query.filter_by(call_id=call_id).first()
        except Exception as e:
            logger.error(f"Error fetching conversation by call_id: {e}")
            return None
    
    @staticmethod
    def get_by_uuid(uuid: str) -> ConversationHistory:
        """Get conversation by UUID"""
        try:
            return ConversationHistory.query.filter_by(uuid=uuid).first()
        except Exception as e:
            logger.error(f"Error fetching conversation by uuid: {e}")
            return None
    
    @staticmethod
    def get_by_caller_number(caller_number: str, limit: int = 10) -> list:
        """Get recent conversations for a caller"""
        try:
            return ConversationHistory.query.filter_by(
                caller_number=caller_number
            ).order_by(
                desc(ConversationHistory.created_at)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching conversations for caller: {e}")
            return []
    
    @staticmethod
    def get_by_dnid(dnid: str, limit: int = 100) -> list:
        """Get recent conversations for a DID"""
        try:
            return ConversationHistory.query.filter_by(
                dnid=dnid
            ).order_by(
                desc(ConversationHistory.created_at)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching conversations for DNID: {e}")
            return []
    
    @staticmethod
    def get_by_intent(detected_intent: str, limit: int = 50) -> list:
        """Get conversations by detected intent"""
        try:
            return ConversationHistory.query.filter_by(
                detected_intent=detected_intent
            ).order_by(
                desc(ConversationHistory.created_at)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching conversations by intent: {e}")
            return []
    
    @staticmethod
    def get_by_sentiment(sentiment: str, limit: int = 50) -> list:
        """Get conversations by sentiment"""
        try:
            return ConversationHistory.query.filter_by(
                dominant_sentiment=sentiment
            ).order_by(
                desc(ConversationHistory.created_at)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching conversations by sentiment: {e}")
            return []
    
    @staticmethod
    def get_pending_actions(limit: int = 50) -> list:
        """Get conversations with action_required"""
        try:
            return ConversationHistory.query.filter(
                ConversationHistory.action_required.isnot(None)
            ).order_by(
                desc(ConversationHistory.created_at)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching pending actions: {e}")
            return []
    
    @staticmethod
    def get_transfers(limit: int = 50) -> list:
        """Get transferred conversations"""
        try:
            return ConversationHistory.query.filter(
                ConversationHistory.transfer_timestamp.isnot(None)
            ).order_by(
                desc(ConversationHistory.transfer_timestamp)
            ).limit(limit).all()
        except Exception as e:
            logger.error(f"Error fetching transfers: {e}")
            return []
    
    @staticmethod
    def update_conversation(
        uuid: str,
        **kwargs
    ) -> ConversationHistory:
        """
        Update conversation record
        
        Args:
            uuid: Conversation UUID
            **kwargs: Fields to update
        
        Returns:
            Updated ConversationHistory or None
        """
        try:
            record = ConversationHistory.query.filter_by(uuid=uuid).first()
            if not record:
                logger.error(f"Conversation not found: {uuid}")
                return None
            
            # Update fields
            for key, value in kwargs.items():
                if hasattr(record, key):
                    setattr(record, key, value)
            
            db.session.commit()
            logger.info(f"✓ Conversation updated: {uuid}")
            return record
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"Error updating conversation: {e}", exc_info=True)
            return None
    
    @staticmethod
    def get_statistics(dnid: str = None, start_date: datetime = None, end_date: datetime = None) -> dict:
        """
        Get conversation statistics
        
        Args:
            dnid: Optional DID filter
            start_date: Optional start date
            end_date: Optional end date
        
        Returns:
            Statistics dict
        """
        try:
            query = ConversationHistory.query
            
            if dnid:
                query = query.filter_by(dnid=dnid)
            
            if start_date:
                query = query.filter(ConversationHistory.created_at >= start_date)
            
            if end_date:
                query = query.filter(ConversationHistory.created_at <= end_date)
            
            conversations = query.all()
            
            if not conversations:
                return {}
            
            stats = {
                'total_conversations': len(conversations),
                'total_duration': sum(c.call_duration for c in conversations if c.call_duration),
                'average_duration': sum(c.call_duration for c in conversations if c.call_duration) // len(conversations) if conversations else 0,
                'total_turns': sum(c.total_turns for c in conversations if c.total_turns),
                'intents': {},
                'sentiments': {},
                'languages': {},
                'actions_required': sum(1 for c in conversations if c.action_required),
                'transfers': sum(1 for c in conversations if c.transfer_timestamp),
            }
            
            # Aggregate intents, sentiments, languages
            for conv in conversations:
                if conv.detected_intent:
                    stats['intents'][conv.detected_intent] = stats['intents'].get(conv.detected_intent, 0) + 1
                if conv.dominant_sentiment:
                    stats['sentiments'][conv.dominant_sentiment] = stats['sentiments'].get(conv.dominant_sentiment, 0) + 1
                if conv.detected_language:
                    stats['languages'][conv.detected_language] = stats['languages'].get(conv.detected_language, 0) + 1
            
            return stats
            
        except Exception as e:
            logger.error(f"Error getting statistics: {e}", exc_info=True)
            return {}
