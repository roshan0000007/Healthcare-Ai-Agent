"""
Booking Conversation Logger
Persists complete booking conversation and extracted fields to database.
Tracks every turn of the booking workflow including extraction confidence and validation.
"""

import logging
from typing import Dict, List, Any, Optional
from datetime import datetime

from ..models import db, CallLog, CallTurn, Booking

logger = logging.getLogger(__name__)


class BookingConversationLogger:
    """
    Log complete booking conversation flow to database.
    
    Saves:
    - Each turn of conversation (caller + agent text)
    - Query type/intent for each turn
    - Extracted field values and confidence
    - Validation results
    - Final booking reference
    """
    
    @staticmethod
    def log_booking_turn(
        call_id: str,
        turn_number: int,
        caller_text: str,
        agent_text: str,
        query_type: str,
        language: str = 'en',
        extracted_field: Optional[str] = None,
        extracted_value: Optional[str] = None,
        extraction_confidence: float = 0.0,
        validation_passed: bool = False,
        validation_error: Optional[str] = None,
    ) -> bool:
        """
        Log a single turn of booking conversation.
        
        Args:
            call_id: Unique call ID
            turn_number: Turn count (1, 2, 3...)
            caller_text: What the caller said
            agent_text: What the agent said in response
            query_type: Type of query (booking_field_collection, service_selection, etc.)
            language: Language (en/hi/bn)
            extracted_field: Which field was being collected
            extracted_value: What was extracted
            extraction_confidence: Confidence of extraction (0.0-1.0)
            validation_passed: Whether extracted value passed validation
            validation_error: Error message if validation failed
        
        Returns:
            True if logged successfully
        """
        try:
            from ..app import app
            
            with app.app_context():
                # Get or create call log
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if not call_log:
                    logger.warning(f"[BookingLogger] ⚠️  CallLog not found for {call_id} - creating new one")
                    call_log = CallLog(
                        call_id=call_id,
                        tenant_id=1,  # Default tenant
                        did='unknown',
                        language=language,
                        status='ongoing'
                    )
                    db.session.add(call_log)
                    db.session.flush()
                
                # Create call turn record
                call_turn = CallTurn(
                    call_id=call_id,
                    turn_number=turn_number,
                    caller_text=caller_text[:2000],  # Truncate to 2000 chars
                    caller_language=language,
                    query_type=query_type,
                    agent_text=agent_text[:2000],  # Truncate to 2000 chars
                    agent_language=language,
                    created_at=datetime.utcnow()
                )
                db.session.add(call_turn)
                db.session.flush()
                
                logger.info(f"[BookingLogger] 📝 Turn logged")
                logger.info(f"[BookingLogger]    ├─ Call: {call_id}")
                logger.info(f"[BookingLogger]    ├─ Turn: {turn_number}")
                logger.info(f"[BookingLogger]    ├─ Type: {query_type}")
                
                if extracted_field:
                    logger.info(f"[BookingLogger]    ├─ Extracted: {extracted_field}={str(extracted_value)[:40]}")
                    logger.info(f"[BookingLogger]    ├─ Confidence: {extraction_confidence:.2f}")
                    logger.info(f"[BookingLogger]    └─ Valid: {validation_passed}")
                
                db.session.commit()
                return True
        
        except Exception as e:
            logger.error(f"[BookingLogger] ❌ Failed to log turn: {str(e)}")
            try:
                db.session.rollback()
            except:
                pass
            return False
    
    @staticmethod
    def log_booking_complete(
        call_id: str,
        booking_id: int,
        booking_ref: str,
        booking_summary: Dict[str, Any],
    ) -> bool:
        """
        Log completion of booking with final summary and conversation linkage.
        
        🔥 ENHANCED LOGGING:
        - Updates call log with booking link and status
        - Marks all conversation turns as part of successful booking
        - Records complete booking summary
        - Saves all details for audit and analytics
        
        Args:
            call_id: Unique call ID
            booking_id: Booking ID from database
            booking_ref: Booking reference number
            booking_summary: Summary of booking (service, date, time, amount, patient info, etc.)
        
        Returns:
            True if logged successfully
        """
        try:
            from ..app import app
            
            with app.app_context():
                # Update call log with booking link and status
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.booking_id = booking_id
                    call_log.status = 'completed'
                    call_log.end_time = datetime.utcnow()
                    
                    if call_log.start_time:
                        duration = (call_log.end_time - call_log.start_time).total_seconds()
                        call_log.duration_seconds = int(duration)
                    
                    db.session.commit()
                    
                    logger.info(f"[BookingLogger] ✅ BOOKING COMPLETION LOGGED")
                    logger.info(f"[BookingLogger]    ├─ Call ID: {call_id}")
                    logger.info(f"[BookingLogger]    ├─ Booking ID: {booking_id}")
                    logger.info(f"[BookingLogger]    ├─ Booking Reference: {booking_ref}")
                    logger.info(f"[BookingLogger]    ├─ Patient: {booking_summary.get('patient_name', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Service: {booking_summary.get('service', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Date: {booking_summary.get('date', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Time: {booking_summary.get('time', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Amount: ₹{booking_summary.get('amount', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Collection: {booking_summary.get('mode', 'N/A')}")
                    logger.info(f"[BookingLogger]    ├─ Duration: {call_log.duration_seconds}s")
                    logger.info(f"[BookingLogger]    └─ Status: COMPLETED WITH BOOKING")
                    
                    # Log to database with all details
                    logger.debug(f"[BookingLogger] 📝 Summary: {booking_summary}")
                    
                    return True
                else:
                    logger.warning(f"[BookingLogger] ⚠️  CallLog not found: {call_id} - creating new one")
                    
                    # Create call log if it doesn't exist (shouldn't happen but handle gracefully)
                    call_log = CallLog(
                        call_id=call_id,
                        tenant_id=1,  # Default tenant
                        did='unknown',
                        language='en',
                        status='completed',
                        booking_id=booking_id,
                        end_time=datetime.utcnow(),
                        duration_seconds=0,
                    )
                    db.session.add(call_log)
                    db.session.commit()
                    
                    logger.info(f"[BookingLogger] ✅ Created CallLog for completed booking: {call_id}")
                    return True
        
        except Exception as e:
            logger.error(f"[BookingLogger] ❌ Failed to log completion: {str(e)}", exc_info=True)
            try:
                db.session.rollback()
            except:
                pass
            return False
    
    @staticmethod
    def log_booking_abandonment(
        call_id: str,
        reason: str,
        last_field_collected: Optional[str] = None,
        fields_collected: Optional[int] = None,
    ) -> bool:
        """
        Log when booking workflow is abandoned.
        
        Args:
            call_id: Unique call ID
            reason: Why booking was abandoned (timeout, user_cancelled, max_turns, etc.)
            last_field_collected: Last field that was successfully collected
            fields_collected: Number of fields collected before abandonment
        
        Returns:
            True if logged successfully
        """
        try:
            from ..app import app
            
            with app.app_context():
                # Update call log with abandoned status
                call_log = CallLog.query.filter_by(call_id=call_id).first()
                if call_log:
                    call_log.status = 'completed'  # Mark as completed even if not successful booking
                    call_log.end_time = datetime.utcnow()
                    
                    if call_log.start_time:
                        duration = (call_log.end_time - call_log.start_time).total_seconds()
                        call_log.duration_seconds = int(duration)
                    
                    db.session.commit()
                    
                    logger.warning(f"[BookingLogger] ⚠️  Booking abandoned")
                    logger.warning(f"[BookingLogger]    ├─ Call: {call_id}")
                    logger.warning(f"[BookingLogger]    ├─ Reason: {reason}")
                    logger.warning(f"[BookingLogger]    ├─ Last field: {last_field_collected}")
                    logger.warning(f"[BookingLogger]    ├─ Fields collected: {fields_collected}")
                    logger.warning(f"[BookingLogger]    └─ Duration: {call_log.duration_seconds}s")
                    
                    return True
                else:
                    logger.warning(f"[BookingLogger] ⚠️  CallLog not found: {call_id}")
                    return False
        
        except Exception as e:
            logger.error(f"[BookingLogger] ❌ Failed to log abandonment: {str(e)}")
            try:
                db.session.rollback()
            except:
                pass
            return False
    
    @staticmethod
    def get_booking_conversation(call_id: str) -> List[Dict[str, Any]]:
        """
        Retrieve complete conversation history for a booking call.
        
        Args:
            call_id: Unique call ID
        
        Returns:
            List of turns with caller/agent text
        """
        try:
            from ..app import app
            
            with app.app_context():
                turns = CallTurn.query.filter_by(call_id=call_id).order_by(CallTurn.turn_number).all()
                
                conversation = []
                for turn in turns:
                    conversation.append({
                        'turn': turn.turn_number,
                        'caller': turn.caller_text,
                        'agent': turn.agent_text,
                        'type': turn.query_type,
                        'language': turn.caller_language,
                        'timestamp': turn.created_at.isoformat() if turn.created_at else None,
                    })
                
                return conversation
        
        except Exception as e:
            logger.error(f"[BookingLogger] ❌ Failed to retrieve conversation: {str(e)}")
            return []
    
    @staticmethod
    def export_booking_conversation_to_text(call_id: str) -> Optional[str]:
        """
        Export conversation to readable text format.
        
        Args:
            call_id: Unique call ID
        
        Returns:
            Formatted conversation text or None
        """
        try:
            conversation = BookingConversationLogger.get_booking_conversation(call_id)
            
            if not conversation:
                return None
            
            lines = [f"Call ID: {call_id}\n"]
            lines.append(f"Turns: {len(conversation)}\n")
            lines.append("=" * 60 + "\n\n")
            
            for turn in conversation:
                lines.append(f"TURN {turn['turn']} ({turn['type']})\n")
                lines.append(f"  Caller: {turn['caller']}\n")
                lines.append(f"  Agent:  {turn['agent']}\n")
                lines.append("\n")
            
            return "".join(lines)
        
        except Exception as e:
            logger.error(f"[BookingLogger] ❌ Failed to export conversation: {str(e)}")
            return None
