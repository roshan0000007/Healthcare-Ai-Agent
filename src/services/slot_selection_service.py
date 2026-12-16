"""
Slot Selection Service - Enhanced slot management with actual database queries and atomic operations

Features:
- Real database slot querying with availability checking
- Slot capacity atomicity (prevent race conditions)
- Natural language date/time parsing
- Slot alternatives if requested unavailable
- Availability status tracking
"""

import logging
from typing import Optional, List, Dict, Tuple
from datetime import datetime, timedelta
import re

logger = logging.getLogger(__name__)


class SlotSelectionResult:
    """Result of slot selection"""
    
    def __init__(self, success: bool, slot_id: Optional[int] = None, slot_time: Optional[str] = None, 
                 message: str = "", error: Optional[str] = None):
        self.success = success
        self.slot_id = slot_id
        self.slot_time = slot_time
        self.message = message
        self.error = error
    
    def __repr__(self):
        return f"<SlotSelection success={self.success} slot_id={self.slot_id} time={self.slot_time}>"


class SlotSelectionService:
    """
    Manages slot selection with database queries and capacity management
    """
    
    @staticmethod
    def parse_date_input(caller_input: str, language: str = 'en') -> Optional[str]:
        """
        Parse date from caller input (natural language or specific date)
        
        Args:
            caller_input: Caller's date preference
            language: Language code
        
        Returns:
            Date in YYYY-MM-DD format or None if unparseable
        """
        try:
            text = caller_input.lower().strip()
            today = datetime.now().date()
            
            # Hindi date patterns
            if language in ['hi', 'hi-IN']:
                if any(word in text for word in ['आज', 'aaj']):
                    return today.isoformat()
                elif any(word in text for word in ['कल', 'kal']):
                    return (today + timedelta(days=1)).isoformat()
                elif any(word in text for word in ['परसों', 'parson']):
                    return (today + timedelta(days=2)).isoformat()
            
            # Bengali date patterns
            if language in ['bn', 'bn-IN']:
                if any(word in text for word in ['আজ', 'aaj']):
                    return today.isoformat()
                elif any(word in text for word in ['আগামীকাল', 'kal']):
                    return (today + timedelta(days=1)).isoformat()
            
            # English and fallback patterns
            if any(word in text for word in ['today', 'aaj', 'आज']):
                return today.isoformat()
            elif any(word in text for word in ['tomorrow', 'kal', 'कल']):
                return (today + timedelta(days=1)).isoformat()
            elif any(word in text for word in ['day after', 'next day', 'परसों']):
                return (today + timedelta(days=2)).isoformat()
            
            # Try to extract specific day (e.g., "29th", "29", "15")
            day_match = re.search(r'(\d{1,2})', text)
            if day_match:
                day = int(day_match.group(1))
                if 1 <= day <= 31:
                    target_date = today.replace(day=day)
                    
                    # If day is in past, use next month
                    if target_date < today:
                        if today.month == 12:
                            target_date = target_date.replace(year=today.year + 1, month=1)
                        else:
                            target_date = target_date.replace(month=today.month + 1)
                    
                    return target_date.isoformat()
            
            # Try ISO format (YYYY-MM-DD)
            if re.match(r'\d{4}-\d{2}-\d{2}', caller_input):
                parsed_date = datetime.strptime(caller_input, '%Y-%m-%d').date()
                if parsed_date >= today:
                    return parsed_date.isoformat()
            
            logger.warning(f"[SlotSelection] ⚠️ Could not parse date: {caller_input}")
            return None
        
        except Exception as e:
            logger.error(f"[SlotSelection] ❌ Error parsing date: {e}")
            return None
    
    @staticmethod
    def parse_time_preference(caller_input: str, language: str = 'en') -> Optional[str]:
        """
        Parse time preference from caller input (morning, afternoon, evening, specific time)
        
        Args:
            caller_input: Caller's time preference
            language: Language code
        
        Returns:
            Time preference (morning, afternoon, evening) or None
        """
        try:
            text = caller_input.lower().strip()
            
            # Morning (6 AM - 12 PM)
            if any(word in text for word in ['morning', 'सुबह', 'সকাল', 'early', 'am', '09', '10', '11']):
                return 'morning'
            
            # Afternoon (12 PM - 5 PM)
            elif any(word in text for word in ['afternoon', 'दोपहर', 'বিকাল', 'pm', '14', '15', '16', '17']):
                return 'afternoon'
            
            # Evening (5 PM - 9 PM)
            elif any(word in text for word in ['evening', 'शाम', 'সন্ধ্যা', 'late', '18', '19', '20']):
                return 'evening'
            
            # Try to extract specific time (HH:MM format)
            time_match = re.search(r'(\d{1,2}):(\d{2})', caller_input)
            if time_match:
                hour = int(time_match.group(1))
                if 6 <= hour < 12:
                    return 'morning'
                elif 12 <= hour < 17:
                    return 'afternoon'
                elif 17 <= hour < 21:
                    return 'evening'
            
            logger.warning(f"[SlotSelection] ⚠️ Could not parse time preference: {caller_input}")
            return None
        
        except Exception as e:
            logger.error(f"[SlotSelection] ❌ Error parsing time: {e}")
            return None
    
    @staticmethod
    def get_available_slots(tenant_id: int, date: str, time_preference: Optional[str] = None,
                           collection_mode: Optional[str] = None, limit: int = 5) -> Tuple[bool, List[Dict], Optional[str]]:
        """
        Query database for available slots on a specific date
        
        Args:
            tenant_id: Tenant ID
            date: Date in YYYY-MM-DD format
            time_preference: 'morning', 'afternoon', or 'evening' (optional)
            collection_mode: 'center' or 'home' (optional)
            limit: Max slots to return
        
        Returns:
            (success, slot_list, error_message)
            slot_list contains dicts with keys: slot_id, date, start_time, end_time, available
        """
        try:
            from ..models import db, Slot
            
            parsed_date = datetime.strptime(date, '%Y-%m-%d').date()
            today = datetime.now().date()
            
            # Validate date
            if parsed_date < today:
                error_msg = f"Cannot book slots in the past ({date})"
                logger.warning(f"[SlotSelection] ⚠️ {error_msg}")
                return False, [], error_msg
            
            # Query slots
            query = Slot.query.filter(
                Slot.tenant_id == tenant_id,
                Slot.date == parsed_date,
                Slot.booked < Slot.capacity  # Available capacity
            )
            
            # Filter by collection mode if specified
            if collection_mode:
                query = query.filter(Slot.mode == collection_mode)
            
            # Filter by time preference if specified
            if time_preference:
                if time_preference == 'morning':
                    query = query.filter(Slot.start >= '06:00:00', Slot.start < '12:00:00')
                elif time_preference == 'afternoon':
                    query = query.filter(Slot.start >= '12:00:00', Slot.start < '17:00:00')
                elif time_preference == 'evening':
                    query = query.filter(Slot.start >= '17:00:00', Slot.start <= '21:00:00')
            
            # Order by start time and limit
            slots = query.order_by(Slot.start).limit(limit).all()
            
            if not slots:
                error_msg = f"No available slots for {date} with given preferences"
                logger.info(f"[SlotSelection] ℹ️ {error_msg}")
                return False, [], error_msg
            
            # Convert to result format
            slot_results = []
            for slot in slots:
                available_capacity = slot.capacity - slot.booked
                slot_results.append({
                    'slot_id': slot.id,
                    'date': slot.date.isoformat(),
                    'start_time': str(slot.start),
                    'end_time': str(slot.end),
                    'available': available_capacity,
                    'mode': slot.mode,
                })
            
            logger.info(f"[SlotSelection] ✅ Found {len(slot_results)} available slots for {date}")
            for i, slot in enumerate(slot_results, 1):
                logger.info(f"[SlotSelection]    {i}. {slot['start_time']} - {slot['end_time']} ({slot['available']} available)")
            
            return True, slot_results, None
        
        except Exception as e:
            error_msg = f"Error querying slots: {str(e)}"
            logger.error(f"[SlotSelection] ❌ {error_msg}")
            return False, [], error_msg
    
    @staticmethod
    def select_slot(tenant_id: int, slot_id: int, booking_id: Optional[int] = None) -> SlotSelectionResult:
        """
        Select and book a specific slot with atomic capacity check
        
        Args:
            tenant_id: Tenant ID
            slot_id: Slot ID to book
            booking_id: Associated booking ID (optional)
        
        Returns:
            SlotSelectionResult with success status and details
        """
        try:
            from ..models import db, Slot, Booking
            
            # Use transaction for atomic operation
            db.session.begin_nested()
            
            # Get slot with row-level lock (SELECT FOR UPDATE)
            slot = db.session.query(Slot).filter(
                Slot.id == slot_id,
                Slot.tenant_id == tenant_id
            ).with_for_update().first()
            
            if not slot:
                logger.warning(f"[SlotSelection] ⚠️ Slot not found: slot_id={slot_id}")
                return SlotSelectionResult(
                    success=False,
                    error="Slot not found"
                )
            
            # Check capacity
            if slot.booked >= slot.capacity:
                logger.warning(f"[SlotSelection] ⚠️ Slot full: slot_id={slot_id}, booked={slot.booked}, capacity={slot.capacity}")
                return SlotSelectionResult(
                    success=False,
                    error="Slot is now full (someone just booked it)"
                )
            
            # Increment booked count
            slot.booked += 1
            db.session.add(slot)
            db.session.commit()
            
            logger.info(f"[SlotSelection] ✅ Slot selected: slot_id={slot_id}, time={slot.start}, now booked: {slot.booked}/{slot.capacity}")
            
            return SlotSelectionResult(
                success=True,
                slot_id=slot_id,
                slot_time=str(slot.start),
                message=f"Slot confirmed for {slot.date} at {slot.start}"
            )
        
        except Exception as e:
            db.session.rollback()
            error_msg = f"Error selecting slot: {str(e)}"
            logger.error(f"[SlotSelection] ❌ {error_msg}")
            return SlotSelectionResult(
                success=False,
                error=error_msg
            )
    
    @staticmethod
    def format_slot_options_for_caller(slots: List[Dict], language: str = 'en') -> str:
        """
        Format available slots as natural language for caller
        
        Args:
            slots: List of slot dicts from get_available_slots
            language: Language code
        
        Returns:
            Natural language description of available slots
        """
        try:
            if not slots:
                if language == 'hi':
                    return "दुर्भाग्य से इस समय कोई स्लॉट उपलब्ध नहीं है।"
                elif language == 'bn':
                    return "দুর্ভাগ্যবশত এখন কোনো স্লট উপলব্ধ নেই।"
                else:
                    return "Unfortunately, no slots are available at this time."
            
            # Format each slot
            if language == 'hi':
                slot_texts = []
                for slot in slots:
                    time_str = slot['start_time'][:5]  # HH:MM
                    slot_texts.append(f"{time_str} बजे")
                result = "उपलब्ध समय: " + ", ".join(slot_texts) + " हैं। कौन सा समय आपके लिए सुविधाजनक है?"
            
            elif language == 'bn':
                slot_texts = []
                for slot in slots:
                    time_str = slot['start_time'][:5]  # HH:MM
                    slot_texts.append(f"{time_str}-এ")
                result = "উপলব্ধ সময়: " + ", ".join(slot_texts) + "। কোনটি আপনার জন্য সুবিধাজনক?"
            
            else:  # English
                slot_texts = []
                for i, slot in enumerate(slots, 1):
                    time_str = slot['start_time'][:5]  # HH:MM
                    slot_texts.append(f"{i}. {time_str}")
                result = "Available slots: " + ", ".join(slot_texts) + ". Which time works for you?"
            
            logger.info(f"[SlotSelection] 📋 Formatted {len(slots)} slots for caller")
            return result
        
        except Exception as e:
            logger.error(f"[SlotSelection] ❌ Error formatting slots: {e}")
            return "Available slots: Please check the system."
    
    @staticmethod
    def parse_slot_selection(caller_input: str, available_slots: List[Dict]) -> Optional[int]:
        """
        Parse caller's slot selection from their response
        
        Args:
            caller_input: What caller said (e.g., "first one", "9:30", "option 2")
            available_slots: Available slots to match against
        
        Returns:
            Slot ID of selected slot, or None if unparseable
        """
        try:
            text = caller_input.lower().strip()
            
            # Option number (e.g., "first", "2", "option 3")
            option_match = re.search(r'(first|second|third|1st|2nd|3rd|option\s+(\d+)|#?(\d+))', text)
            if option_match:
                # Map to slot index
                option_text = option_match.group(1).lower()
                if 'first' in option_text or '1st' in option_text:
                    slot_index = 0
                elif 'second' in option_text or '2nd' in option_text:
                    slot_index = 1
                elif 'third' in option_text or '3rd' in option_text:
                    slot_index = 2
                else:
                    # Try to extract number
                    num_match = re.search(r'\d+', option_text)
                    if num_match:
                        slot_index = int(num_match.group(0)) - 1  # Convert to 0-indexed
                    else:
                        slot_index = None
                
                if slot_index is not None and 0 <= slot_index < len(available_slots):
                    slot_id = available_slots[slot_index]['slot_id']
                    logger.info(f"[SlotSelection] 🎯 Caller selected slot index {slot_index}: slot_id={slot_id}")
                    return slot_id
            
            # Time match (e.g., "9:30", "09:30", "nine thirty")
            time_match = re.search(r'(\d{1,2}):(\d{2})', caller_input)
            if time_match:
                hour = int(time_match.group(1))
                minute = int(time_match.group(2))
                requested_time = f"{hour:02d}:{minute:02d}"
                
                for slot in available_slots:
                    slot_time = slot['start_time'][:5]  # HH:MM
                    if slot_time == requested_time:
                        slot_id = slot['slot_id']
                        logger.info(f"[SlotSelection] 🎯 Caller selected time {requested_time}: slot_id={slot_id}")
                        return slot_id
            
            logger.warning(f"[SlotSelection] ⚠️ Could not parse slot selection: {caller_input}")
            return None
        
        except Exception as e:
            logger.error(f"[SlotSelection] ❌ Error parsing slot selection: {e}")
            return None


def get_slot_selection_service() -> SlotSelectionService:
    """Get singleton instance"""
    return SlotSelectionService()
