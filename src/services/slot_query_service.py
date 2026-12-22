"""
Slot Query Service
Queries available slots from MySQL, formats naturally in target language
Handles date parsing (today, tomorrow, specific dates)
Checks slot capacity vs booked count
"""

import logging
from typing import Optional, Dict, Any, List, Tuple
from datetime import datetime, timedelta
import re

from ..models import db, Slot

logger = logging.getLogger(__name__)


class SlotInfo:
    """Information about an available slot"""
    
    def __init__(self, slot_id: int, date: str, time: str, mode: str, 
                 available: int, booked: int):
        self.slot_id = slot_id
        self.date = date  # YYYY-MM-DD
        self.time = time  # HH:MM
        self.mode = mode  # 'center' or 'home'
        self.available = available
        self.booked = booked
        self.capacity = available + booked
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'slot_id': self.slot_id,
            'date': self.date,
            'time': self.time,
            'mode': self.mode,
            'available': self.available,
            'booked': self.booked,
            'capacity': self.capacity,
        }
    
    def is_available(self) -> bool:
        """Check if slot has availability"""
        return self.available > 0
    
    def get_availability_text(self, language: str = 'en') -> str:
        """Get human-readable availability text"""
        if not self.is_available():
            if language == 'hi':
                return "भरा हुआ"
            elif language == 'bn':
                return "পূর্ণ"
            else:
                return "Full"
        
        ratio = self.available
        if language == 'hi':
            if ratio > 5:
                return "बहुत उपलब्ध"
            else:
                return f"{ratio} स्लॉट उपलब्ध"
        elif language == 'bn':
            if ratio > 5:
                return "অনেক উপলব্ধ"
            else:
                return f"{ratio} স্লট উপলব্ধ"
        else:
            if ratio > 5:
                return "Very available"
            else:
                return f"{ratio} slots available"


class SlotQueryService:
    """
    Service for querying available slots
    
    Features:
    - Query slots by date range
    - Parse natural date expressions (today, tomorrow, etc.)
    - Format slots naturally in multiple languages
    - Check capacity and availability
    - Suggest alternatives if requested slot unavailable
    """
    
    @staticmethod
    def parse_date_expression(date_expr: str, language: str = 'en') -> Optional[str]:
        """
        Parse natural date expressions to YYYY-MM-DD format
        
        Args:
            date_expr: User input (e.g., "today", "tomorrow", "29th", specific date)
            language: Language (en/hi/bn)
        
        Returns:
            Date in YYYY-MM-DD format, or None if can't parse
        """
        try:
            expr_original = date_expr.strip()
            expr_lower = expr_original.lower()
            today = datetime.now().date()
            
            logger.debug(f"[SlotQuery] 📅 Parsing date: '{expr_original}' (language: {language})")
            
            # English expressions
            if language in ['en', 'en-IN']:
                if any(word in expr_lower for word in ['today', 'aaj', 'today']):
                    return today.isoformat()
                elif any(word in expr_lower for word in ['tomorrow', 'kal', 'tomorrow']):
                    return (today + timedelta(days=1)).isoformat()
                elif any(word in expr_lower for word in ['day after', 'next day']):
                    return (today + timedelta(days=2)).isoformat()
            
            # Hindi expressions
            if language in ['hi', 'hi-IN']:
                # TODAY: आज, aaj, aaj
                hindi_today_devanagari = ['आज']  # Devanagari
                hindi_today_hinglish = ['aaj', 'aaj', 'aajka', 'aaj ka']  # Hinglish/romanized
                
                if any(word in expr_lower for word in hindi_today_hinglish) or any(word in expr_original for word in hindi_today_devanagari):
                    logger.debug(f"[SlotQuery] ✅ Parsed as TODAY (Hindi)")
                    return today.isoformat()
                
                # TOMORROW: कल, kal, kal, कल आएंगे, कल आना
                hindi_tomorrow_devanagari = ['कल']  # Devanagari
                hindi_tomorrow_hinglish = ['kal', 'kal', 'kal aana', 'kal aayenge', 'kl', 'kaal']  # Hinglish variants
                
                if any(word in expr_lower for word in hindi_tomorrow_hinglish) or any(word in expr_original for word in hindi_tomorrow_devanagari):
                    logger.debug(f"[SlotQuery] ✅ Parsed as TOMORROW (Hindi)")
                    return (today + timedelta(days=1)).isoformat()
                
                # PARSO (Day after tomorrow): परसों, parso, parson, prs
                hindi_parso_devanagari = ['परसों', 'परसो']  # Devanagari
                hindi_parso_hinglish = ['parso', 'parson', 'prs', 'parsoo']  # Hinglish variants
                
                if any(word in expr_lower for word in hindi_parso_hinglish) or any(word in expr_original for word in hindi_parso_devanagari):
                    logger.debug(f"[SlotQuery] ✅ Parsed as DAY AFTER TOMORROW (Hindi)")
                    return (today + timedelta(days=2)).isoformat()
            
            # Bengali expressions
            if language in ['bn', 'bn-IN']:
                if any(word in expr_lower for word in ['আজ', 'aaj', 'আজ']):
                    return today.isoformat()
                elif any(word in expr_lower for word in ['আগামীকাল', 'kal', 'আগামীকাল']):
                    return (today + timedelta(days=1)).isoformat()
            
            # Try to parse as specific date (DD, D, 29th, 29, etc.)
            day_match = re.search(r'(\d{1,2})', expr_lower)
            if day_match:
                day = int(day_match.group(1))
                if 1 <= day <= 31:
                    # Assume current or next month
                    target_date = today.replace(day=day)
                    
                    # If day is in past, use next month
                    if target_date < today:
                        # Try next month
                        if today.month == 12:
                            target_date = target_date.replace(year=today.year + 1, month=1)
                        else:
                            target_date = target_date.replace(month=today.month + 1)
                    
                    return target_date.isoformat()
            
            # Try ISO format (YYYY-MM-DD)
            if re.match(r'\d{4}-\d{2}-\d{2}', date_expr):
                parsed_date = datetime.strptime(date_expr, '%Y-%m-%d').date()
                if parsed_date >= today:
                    return parsed_date.isoformat()
            
            logger.warning(f"[SlotQuery] ⚠️ Could not parse date expression: '{expr_original}'")
            logger.warning(f"[SlotQuery]    Language: {language}")
            logger.warning(f"[SlotQuery]    Will trigger re-ask prompt instead of stalling")
            return None
        
        except Exception as e:
            logger.error(f"[SlotQuery] ❌ Error parsing date: {e}")
            logger.error(f"[SlotQuery]    Will trigger re-ask prompt")
            return None
    
    @staticmethod
    def ensure_slots_for_date(tenant_id: int, slot_date, modes=('center', 'home')) -> int:
        """
        🔥 Create the day's real slot rows from clinic operating hours if none exist yet.
        
        The slots table was empty, so no time the caller picked could be stored against a
        real slot. Slots are generated per date on first request (idempotent), e.g.
        center 07:00–21:00 and home 07:00–20:00 in 60-min slots, capacity 10 each.
        Configure via .env: SLOT_START_HOUR, SLOT_CENTER_END_HOUR, SLOT_HOME_END_HOUR,
        SLOT_DURATION_MIN, SLOT_DEFAULT_CAPACITY. Must run inside app context.
        
        Returns number of slot rows created.
        """
        import os
        from datetime import time as _time, date as _date
        if isinstance(slot_date, str):
            slot_date = datetime.strptime(slot_date, '%Y-%m-%d').date()
        if slot_date < _date.today():
            return 0
        
        start_hour = int(os.getenv('SLOT_START_HOUR', '7'))
        end_hours = {'center': int(os.getenv('SLOT_CENTER_END_HOUR', '21')),
                     'home': int(os.getenv('SLOT_HOME_END_HOUR', '20'))}
        duration = max(15, int(os.getenv('SLOT_DURATION_MIN', '60')))
        capacity = max(1, int(os.getenv('SLOT_DEFAULT_CAPACITY', '10')))
        
        created = 0
        try:
            for mode in modes:
                exists = Slot.query.filter(
                    Slot.tenant_id == tenant_id, Slot.date == slot_date,
                    Slot.mode == mode, Slot.capacity > 0,   # placeholders (capacity 0) don't count
                ).first()
                if exists:
                    continue
                minute = start_hour * 60
                end_minute = end_hours.get(mode, 20) * 60
                while minute + duration <= end_minute:
                    s = _time(minute // 60, minute % 60)
                    e_min = minute + duration
                    e = _time(e_min // 60, e_min % 60) if e_min < 24 * 60 else _time(23, 59)
                    db.session.add(Slot(tenant_id=tenant_id, date=slot_date, start=s, end=e,
                                        mode=mode, capacity=capacity, booked=0,
                                        created_at=datetime.utcnow()))
                    created += 1
                    minute += duration
            if created:
                db.session.commit()
                logger.info(f"[SlotQuery] 🗓️ Generated {created} slots for {slot_date} (tenant {tenant_id}, "
                            f"{start_hour}:00 start, {duration}min, capacity {capacity})")
        except Exception as e:
            db.session.rollback()
            logger.error(f"[SlotQuery] ❌ Slot generation failed for {slot_date}: {e}")
            return 0
        return created
    
    @staticmethod
    def get_available_slots(
        tenant_id: int,
        date: str,
        collection_mode: Optional[str] = None,
        min_days_ahead: int = 0,
        max_days_ahead: int = 30,
    ) -> List[SlotInfo]:
        """
        Get available slots for a specific date
        
        Args:
            tenant_id: Tenant ID
            date: Date in YYYY-MM-DD format
            collection_mode: Optional 'center' or 'home'
            min_days_ahead: Don't show slots before N days
            max_days_ahead: Don't show slots after N days
        
        Returns:
            List of available slots
        """
        try:
            parsed_date = datetime.strptime(date, '%Y-%m-%d').date()
            today = datetime.now().date()
            
            # Validate date is not in past
            if parsed_date < today:
                logger.warning(f"[SlotQuery] Requested date in past: {date}")
                return []
            
            # Validate date is within range
            days_ahead = (parsed_date - today).days
            if days_ahead < min_days_ahead or days_ahead > max_days_ahead:
                logger.warning(f"[SlotQuery] Date outside valid range: {date} (days_ahead: {days_ahead})")
                return []
            
            logger.info(f"[SlotQuery] Querying slots for {date}, tenant={tenant_id}")
            
            # 🔥 Make sure the day's real slots exist before querying
            SlotQueryService.ensure_slots_for_date(tenant_id, parsed_date)
            
            # Query slots (capacity 0 = placeholder rows, never offered)
            query = Slot.query.filter(
                Slot.tenant_id == tenant_id,
                Slot.date == parsed_date,
                Slot.capacity > 0,
            )
            
            # Today: don't offer slots that have already started (+30 min buffer)
            if parsed_date == today:
                cutoff = (datetime.now() + timedelta(minutes=30)).time()
                query = query.filter(Slot.start >= cutoff)
            
            # Filter by collection mode if specified
            if collection_mode:
                query = query.filter(Slot.mode == collection_mode)
            
            # Get slots
            slots = query.order_by(Slot.start).all()
            
            if not slots:
                logger.info(f"[SlotQuery] No slots available for {date}")
                return []
            
            # Convert to SlotInfo objects, filtering for available capacity
            slot_infos = []
            for slot in slots:
                # Check if slot has available capacity
                booked_count = db.session.query(db.func.count()).filter(
                    Slot.id == slot.id
                ).scalar()
                
                available = slot.capacity - slot.booked
                if available > 0:
                    slot_infos.append(SlotInfo(
                        slot_id=slot.id,
                        date=slot.date.isoformat(),
                        time=slot.start.strftime('%H:%M'),
                        mode=slot.mode,
                        available=available,
                        booked=slot.booked,
                    ))
            
            logger.info(f"[SlotQuery] Found {len(slot_infos)} available slots")
            return slot_infos
        
        except Exception as e:
            logger.error(f"[SlotQuery] Error querying slots: {e}")
            return []
    
    @staticmethod
    def get_available_dates(
        tenant_id: int,
        days_ahead: int = 30,
        collection_mode: Optional[str] = None,
    ) -> List[str]:
        """
        Get list of dates with available slots
        
        Args:
            tenant_id: Tenant ID
            days_ahead: Look ahead N days
            collection_mode: Optional filter
        
        Returns:
            List of dates with available slots (YYYY-MM-DD format)
        """
        try:
            today = datetime.now().date()
            dates_with_slots = []
            
            for i in range(1, days_ahead + 1):
                check_date = (today + timedelta(days=i)).isoformat()
                
                slots = SlotQueryService.get_available_slots(
                    tenant_id=tenant_id,
                    date=check_date,
                    collection_mode=collection_mode,
                )
                
                if slots:
                    dates_with_slots.append(check_date)
            
            logger.info(f"[SlotQuery] Found {len(dates_with_slots)} dates with available slots")
            return dates_with_slots
        
        except Exception as e:
            logger.error(f"[SlotQuery] Error getting available dates: {e}")
            return []
    
    @staticmethod
    def format_slot_naturally(slot: SlotInfo, language: str = 'en') -> str:
        """
        Format slot information in natural language
        
        Args:
            slot: SlotInfo object
            language: Language (en/hi/bn)
        
        Returns:
            Natural language description
        """
        date_obj = datetime.strptime(slot.date, '%Y-%m-%d').date()
        today = datetime.now().date()
        
        # Relative date description
        if date_obj == today:
            if language == 'hi':
                date_desc = "आज"
            elif language == 'bn':
                date_desc = "আজ"
            else:
                date_desc = "today"
        elif date_obj == today + timedelta(days=1):
            if language == 'hi':
                date_desc = "कल"
            elif language == 'bn':
                date_desc = "আগামীকাল"
            else:
                date_desc = "tomorrow"
        else:
            # Format as day name and date
            day_name = date_obj.strftime('%A')
            date_num = date_obj.strftime('%d %B')
            date_desc = f"{day_name}, {date_num}"
        
        # Time description
        time_desc = slot.time
        
        # Mode description
        if language == 'hi':
            mode_desc = "घर पर" if slot.mode == 'home' else "केंद्र पर"
        elif language == 'bn':
            mode_desc = "বাড়িতে" if slot.mode == 'home' else "কেন্দ্রে"
        else:
            mode_desc = "home" if slot.mode == 'home' else "center"
        
        # Availability
        avail_text = slot.get_availability_text(language)
        
        if language == 'hi':
            return f"{date_desc}, {time_desc} ({mode_desc}) - {avail_text}"
        elif language == 'bn':
            return f"{date_desc}, {time_desc} ({mode_desc}) - {avail_text}"
        else:
            return f"{date_desc} at {time_desc} ({mode_desc}) - {avail_text}"
    
    @staticmethod
    def get_slot_by_id(slot_id: int) -> Optional[SlotInfo]:
        """Get slot by ID"""
        try:
            slot = Slot.query.get(slot_id)
            if not slot:
                return None
            
            available = slot.capacity - slot.booked
            
            return SlotInfo(
                slot_id=slot.id,
                date=slot.date.isoformat(),
                time=slot.start.strftime('%H:%M'),
                mode=slot.mode,
                available=available,
                booked=slot.booked,
            )
        except Exception as e:
            logger.error(f"[SlotQuery] Error getting slot: {e}")
            return None
    
    @staticmethod
    def reserve_slot(slot_id: int, booking_id: int) -> Tuple[bool, Optional[str]]:
        """
        Reserve a slot for a booking
        
        Args:
            slot_id: Slot ID
            booking_id: Booking ID
        
        Returns:
            Tuple: (success, error_message)
        """
        try:
            slot = Slot.query.get(slot_id)
            if not slot:
                return False, "Slot not found"
            
            # Check availability
            available = slot.capacity - slot.booked
            if available <= 0:
                return False, "Slot is full"
            
            # Increment booked count
            slot.booked += 1
            db.session.commit()
            
            logger.info(f"[SlotReserve] Reserved slot {slot_id} for booking {booking_id}")
            return True, None
        
        except Exception as e:
            db.session.rollback()
            error = f"Error reserving slot: {str(e)}"
            logger.error(f"[SlotReserve] {error}")
            return False, error


def get_slot_query_service() -> SlotQueryService:
    """Get singleton instance"""
    return SlotQueryService()
