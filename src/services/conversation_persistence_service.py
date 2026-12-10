"""
Conversation Persistence Service - Saves call conversation to database

Requirements:
- Execute exactly ONE INSERT into conversation_history per call
- Use idempotency guard to prevent duplicates
- Preserve complete conversation text
- Include all turn details
- Link booking reference if applicable
"""

import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)


class ConversationPersistenceService:
    """
    Handles final conversation persistence to database
    """
    
    @staticmethod
    async def save_conversation_history(
        call_session,
        tenant_id: int,
        did: str,
        caller_number: str,
    ) -> Optional[str]:
        """
        Save complete conversation to conversation_history table (EXACTLY ONCE)
        
        Args:
            call_session: CallSession instance
            tenant_id: Tenant ID
            did: Called number (DID)
            caller_number: Caller's phone number
        
        Returns:
            Conversation history ID/UUID or None if failed
        """
        try:
            # Idempotency check: only save if not already saved
            if call_session.conversation_finalized:
                logger.info(f"[ConvPersist] {call_session.call_id}: ✅ Already saved (idempotent)")
                return None
            
            from ..models import db
            from sqlalchemy import text
            
            logger.info(f"[ConvPersist] {call_session.call_id}: 💾 Saving conversation to database...")
            
            # Build conversation summary
            conversation_text = call_session.conversation_text
            if not conversation_text or not conversation_text.strip():
                # Reconstruct from turns if not set
                conversation_lines = []
                for turn in call_session.turns:
                    conversation_lines.append(f"Customer: {turn.caller_text}")
                    conversation_lines.append(f"AI: {turn.ai_response}")
                conversation_text = "\n".join(conversation_lines)
            
            # Extract detected intent (from first turn or booking state)
            detected_intent = call_session.detected_intent
            if not detected_intent and call_session.booking_state.status != "not_initiated":
                detected_intent = "booking"
            
            # Prepare data for INSERT
            conversation_data = {
                'call_id': call_session.call_id,
                'tenant_id': tenant_id,
                'detected_intent': detected_intent or 'general_query',
                'detected_language': call_session.language_locked or 'en',
                'conversation_text': conversation_text,
                'turn_count': call_session.turn_count,
                'booking_attempted': call_session.booking_state.status != "not_initiated",
                'booking_successful': call_session.booking_state.status == "confirmed",
                'booking_ref': call_session.booking_state.booking_ref,
                'duration_seconds': int(
                    (call_session.call_ended_at - call_session.created_at).total_seconds()
                ) if call_session.call_ended_at else 0,
            }
            
            # Execute INSERT using raw SQL to ensure exactly one operation
            insert_sql = """
            INSERT INTO conversation_history (
                call_id, tenant_id, detected_intent, detected_language,
                conversation_text, turn_count, booking_attempted, booking_successful,
                booking_ref, duration_seconds, created_at
            ) VALUES (
                :call_id, :tenant_id, :detected_intent, :detected_language,
                :conversation_text, :turn_count, :booking_attempted, :booking_successful,
                :booking_ref, :duration_seconds, NOW()
            )
            """
            
            try:
                db.session.execute(
                    text(insert_sql),
                    conversation_data
                )
                db.session.commit()
                
                logger.info(f"[ConvPersist] {call_session.call_id}: ✅ Conversation saved")
                logger.info(f"[ConvPersist] {call_session.call_id}:    Turns: {call_session.turn_count}")
                logger.info(f"[ConvPersist] {call_session.call_id}:    Intent: {detected_intent}")
                logger.info(f"[ConvPersist] {call_session.call_id}:    Booking: {call_session.booking_state.booking_ref or 'None'}")
                
                # Mark as finalized (idempotency guard)
                call_session.conversation_finalized = True
                
                return call_session.call_id
            
            except Exception as db_error:
                logger.error(f"[ConvPersist] {call_session.call_id}: ❌ Database error: {db_error}")
                db.session.rollback()
                return None
        
        except Exception as e:
            logger.error(f"[ConvPersist] Error saving conversation: {e}", exc_info=True)
            return None
    
    @staticmethod
    async def update_call_session_record(
        call_session,
        tenant_id: int,
    ) -> bool:
        """
        Update call_session table with final call status
        
        Args:
            call_session: CallSession instance
            tenant_id: Tenant ID
        
        Returns:
            True if successful
        """
        try:
            from ..models import db, CallLog
            
            logger.info(f"[ConvPersist] {call_session.call_id}: 📋 Updating call_session record...")
            
            # Find call log
            call_log = CallLog.query.filter_by(call_id=call_session.call_id).first()
            
            if not call_log:
                logger.warning(f"[ConvPersist] {call_session.call_id}: Call log not found")
                return False
            
            # Update with final status
            call_log.status = 'completed'
            call_log.call_end = datetime.utcnow()
            call_log.duration_seconds = int(
                (call_session.call_ended_at - call_session.created_at).total_seconds()
            ) if call_session.call_ended_at else 0
            call_log.language_locked = call_session.language_locked
            
            # Add booking reference if applicable
            if call_session.booking_state.booking_ref:
                # Store booking reference (may need new field in call_logs)
                # For now, store in intent_detected field if available
                call_log.intent_detected = f"booking:{call_session.booking_state.booking_ref}"
            else:
                call_log.intent_detected = call_session.detected_intent or "general"
            
            db.session.commit()
            
            logger.info(f"[ConvPersist] {call_session.call_id}: ✅ Call session record updated")
            logger.info(f"[ConvPersist] {call_session.call_id}:    Status: completed")
            logger.info(f"[ConvPersist] {call_session.call_id}:    Duration: {call_log.duration_seconds}s")
            
            return True
        
        except Exception as e:
            logger.error(f"[ConvPersist] {call_session.call_id}: Error updating call session: {e}")
            return False
