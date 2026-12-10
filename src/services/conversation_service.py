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
        tenant_id: int,  # 🔥 TENANT ISOLATION - Required parameter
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
        total_priya_messages: int = 0,
        dominant_sentiment: str = None,
        action_required: str = None,
        transfer_timestamp: datetime = None,
        speaker: str = None,
    ):
        """
        Save conversation history to database
        
        Args:
            dnid: DID/Phone number called
            userid: User/Agent ID
            tenant_id: 🔥 Tenant ID for data isolation
            campid: Campaign ID
            caller_number: Caller's phone number
            conversation_text: Full conversation transcript
            call_id: Unique call identifier
            call_duration: Duration in seconds
            call_arrived_time: When call arrived
            call_start_time: When call started
            call_end_time: When call ended
            detected_intent: Detected customer intent
            detected_language: Detected language (en, hi, bn)
            intent_confidence: Confidence score 0-1
            sentiment: Sentiment analysis
            extracted_slots: Extracted entities (dict or JSON string)
            key_intents: List of intents
            customer_name: Customer name
            customer_company: Company name
            customer_phone: Customer phone
            customer_email: Customer email
            product_of_interest: Product/Service mentioned
            priority: Priority level
            total_turns: Total conversation turns
            total_customer_messages: Customer message count
            total_priya_messages: Agent message count
            dominant_sentiment: Overall sentiment
            action_required: Action needed
            transfer_timestamp: When call was transferred
            speaker: TTS voice used
        
        Returns:
            ConversationHistory: Saved record or None if error
        """
        try:
            # Convert dicts to JSON strings if needed
            extracted_slots_str = extracted_slots
            if isinstance(extracted_slots, dict):
                extracted_slots_str = json.dumps(extracted_slots)
            
            key_intents_str = key_intents
            if isinstance(key_intents, list):
                key_intents_str = json.dumps(key_intents)
            
            # Create record with tenant_id for isolation
            record = ConversationHistory(
                uuid=str(uuid4()),
                tenant_id=tenant_id,  # 🔥 Explicit tenant tracking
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
                total_priya_messages=total_priya_messages,
                dominant_sentiment=dominant_sentiment,
                action_required=action_required,
                transfer_timestamp=transfer_timestamp,
                speaker=speaker,
            )
            
            # Save to database
            db.session.add(record)
            db.session.commit()
            
            logger.info(f"✓ Conversation saved: {record.uuid} (call_id: {call_id}, tenant_id: {tenant_id})")
            return record
            
        except Exception as e:
            db.session.rollback()
            logger.error(f"✗ Error saving conversation: {e}", exc_info=True)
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
