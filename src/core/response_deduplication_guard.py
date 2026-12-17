"""
Response Deduplication Guard
Prevents the same question from being asked twice when field extraction fails.
Tracks questions by hash and enforces variety or intelligent reracking.
"""

import logging
import hashlib
from typing import Optional, Dict, List, Tuple
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class ResponseDeduplicationGuard:
    """
    Guard to prevent asking the same question twice during field collection.
    
    🔥 CRITICAL REQUIREMENT:
    When a caller's response doesn't match expected format:
    1. First attempt: Ask the same question with slightly different wording
    2. Second attempt: Ask with more explicit guidance/examples
    3. Third attempt: Provide suggestions or offer alternatives
    4. Fourth+ attempts: Escalate to human
    
    This prevents frustration from exact repetition.
    """
    
    _instances: Dict[str, 'ResponseDeduplicationGuard'] = {}
    
    def __init__(self, call_id: str):
        self.call_id = call_id
        
        # Tracking
        self.question_history: List[Dict] = []
        self.last_question: Optional[str] = None
        self.last_question_hash: Optional[str] = None
        self.clarification_count = 0
        self.max_clarifications = 3
        
        # For tracking across multiple attempts at same field
        self.current_field: Optional[str] = None
        self.field_attempt_count = 0
        
        logger.info(f"[DedupeGuard] 🛡️ Created for call: {call_id}")
    
    @classmethod
    def get_or_create(cls, call_id: str) -> 'ResponseDeduplicationGuard':
        """Get existing guard or create new one"""
        if call_id not in cls._instances:
            cls._instances[call_id] = cls(call_id)
        return cls._instances[call_id]
    
    def record_question(self, field_name: str, question_text: str, attempt: int = 1) -> str:
        """
        Record a question asked to the caller.
        
        Args:
            field_name: The booking field being collected (e.g., 'selected_service')
            question_text: The actual question asked
            attempt: Which attempt this is (1 = first time, 2 = rephrase, 3+ = alternative)
        
        Returns:
            Question hash for later reference
        """
        question_hash = self._hash_question(question_text)
        
        # Check if we're switching fields
        if field_name != self.current_field:
            logger.info(f"[DedupeGuard] 🔄 Field changed: {self.current_field} → {field_name}")
            self.current_field = field_name
            self.field_attempt_count = 0
            self.clarification_count = 0
        
        self.field_attempt_count += 1
        
        # Record in history
        self.question_history.append({
            'timestamp': datetime.utcnow(),
            'field': field_name,
            'attempt': attempt,
            'question': question_text,
            'hash': question_hash,
            'full_text': question_text,
        })
        
        self.last_question = question_text
        self.last_question_hash = question_hash
        
        logger.info(f"[DedupeGuard] 📝 Question recorded")
        logger.info(f"[DedupeGuard]    ├─ Field: {field_name}")
        logger.info(f"[DedupeGuard]    ├─ Attempt: {attempt}")
        logger.info(f"[DedupeGuard]    ├─ Hash: {question_hash}")
        logger.info(f"[DedupeGuard]    └─ Question: {question_text[:60]}")
        
        return question_hash
    
    def record_failed_response(self, response_text: str, reason: str = "format_mismatch"):
        """
        Record that caller's response failed extraction/validation.
        
        Args:
            response_text: What the caller said
            reason: Why it failed (format_mismatch, not_found, ambiguous, etc.)
        """
        self.clarification_count += 1
        
        logger.warning(f"[DedupeGuard] ⚠️  Response failed extraction")
        logger.warning(f"[DedupeGuard]    ├─ Field: {self.current_field}")
        logger.warning(f"[DedupeGuard]    ├─ Attempt: {self.field_attempt_count}")
        logger.warning(f"[DedupeGuard]    ├─ Failure reason: {reason}")
        logger.warning(f"[DedupeGuard]    ├─ Clarifications: {self.clarification_count}/{self.max_clarifications}")
        logger.warning(f"[DedupeGuard]    └─ Response: {response_text[:60]}")
    
    def should_escalate_to_human(self) -> bool:
        """
        Determine if we should escalate to human operator.
        
        Returns:
            True if max clarifications exceeded
        """
        should_escalate = self.clarification_count >= self.max_clarifications
        
        if should_escalate:
            logger.warning(f"[DedupeGuard] 🚨 ESCALATION REQUIRED")
            logger.warning(f"[DedupeGuard]    ├─ Field: {self.current_field}")
            logger.warning(f"[DedupeGuard]    ├─ Attempts: {self.field_attempt_count}")
            logger.warning(f"[DedupeGuard]    ├─ Clarifications: {self.clarification_count}")
            logger.warning(f"[DedupeGuard]    └─ Reason: Max clarification attempts exceeded")
        
        return should_escalate
    
    def get_alternative_wording(self, field_name: str, attempt: int) -> Optional[str]:
        """
        Get alternative wording for the same question based on attempt number.
        
        Args:
            field_name: The field being collected
            attempt: Which attempt (1, 2, 3, etc.)
        
        Returns:
            Alternative question text or None
        """
        # Mapping of field names to alternative wordings
        alternatives = {
            'selected_service': {
                1: "Which test or package would you like to book?",
                2: "Could you tell me which service you're interested in? We have blood tests, ultrasounds, CT scans, and more.",
                3: "Let me suggest some options. Are you looking for a blood test, imaging, or something else?"
            },
            'patient_name': {
                1: "What's your name?",
                2: "May I have your full name please?",
                3: "Could you please spell out your name for me?"
            },
            'patient_age': {
                1: "How old are you?",
                2: "What's your age?",
                3: "Could you tell me your date of birth or current age?"
            },
            'patient_gender': {
                1: "What's your gender?",
                2: "Are you male, female, or prefer not to say?",
                3: "Please tell me your gender: Male (M), Female (F), or Other (O)?"
            },
            'preferred_date': {
                1: "When would you like to book the test?",
                2: "What date would be convenient for you?",
                3: "Could you give me a specific date? For example, tomorrow, next Monday, or a date like December 20?"
            },
            'preferred_time': {
                1: "What time would you prefer?",
                2: "Which time slot works best for you?",
                3: "Would you prefer morning (before 12), afternoon (12-5), or evening (after 5)?"
            },
            'collection_mode': {
                1: "Do you prefer home collection or visiting our center?",
                2: "Would you like us to collect the sample from your home, or do you prefer to visit our collection center?",
                3: "For convenience, we offer two options: 1) Free home collection, or 2) Visit our center. Which would you prefer?"
            }
        }
        
        field_alternatives = alternatives.get(field_name, {})
        return field_alternatives.get(attempt)
    
    def should_provide_suggestions(self) -> bool:
        """
        Determine if we should provide suggestions instead of asking again.
        
        Returns:
            True if we should show suggestions/options list
        """
        # On second failed attempt for certain fields, offer suggestions
        return self.field_attempt_count >= 2 and self.clarification_count >= 1
    
    def has_question_repeated(self) -> bool:
        """
        Check if the same question (by hash) has been asked recently.
        
        Returns:
            True if last question is very similar to previous
        """
        if not self.question_history or len(self.question_history) < 2:
            return False
        
        # Get last two questions
        last = self.question_history[-1]
        previous = self.question_history[-2]
        
        # Check if hashes match (same question)
        return last['hash'] == previous['hash'] and last['field'] == previous['field']
    
    def _hash_question(self, question_text: str) -> str:
        """Generate hash of question for comparison"""
        # Normalize: lowercase, remove extra whitespace, remove punctuation
        normalized = " ".join(question_text.lower().split())
        # Remove common punctuation
        for char in '?!.,':
            normalized = normalized.replace(char, '')
        return hashlib.md5(normalized.encode()).hexdigest()[:8]
    
    def get_status(self) -> Dict:
        """Get current status"""
        return {
            'call_id': self.call_id,
            'current_field': self.current_field,
            'field_attempt_count': self.field_attempt_count,
            'clarification_count': self.clarification_count,
            'max_clarifications': self.max_clarifications,
            'should_escalate': self.should_escalate_to_human(),
            'last_question_hash': self.last_question_hash,
            'question_history_length': len(self.question_history),
        }
    
    def reset_field(self):
        """Reset state for new field"""
        logger.info(f"[DedupeGuard] 🔄 Resetting for new field")
        self.current_field = None
        self.field_attempt_count = 0
        self.clarification_count = 0
        self.last_question = None
        self.last_question_hash = None
    
    @classmethod
    def cleanup(cls, call_id: str):
        """Clean up guard instance"""
        if call_id in cls._instances:
            logger.info(f"[DedupeGuard] 🧹 Cleaning up for {call_id}")
            del cls._instances[call_id]
