from flask_sqlalchemy import SQLAlchemy
from datetime import datetime
from sqlalchemy import JSON, Index

db = SQLAlchemy()

class Tenant(db.Model):
    __tablename__ = 'tenants'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    did = db.Column(db.String(20), nullable=False, unique=True)
    greeting_en = db.Column(db.Text, nullable=False)
    greeting_hi = db.Column(db.Text, nullable=False)
    greeting_bn = db.Column(db.Text, nullable=False)
    closing_en = db.Column(db.Text, nullable=False)
    closing_hi = db.Column(db.Text, nullable=False)
    closing_bn = db.Column(db.Text, nullable=False)
    voice_en = db.Column(db.String(100), default='male')
    voice_hi = db.Column(db.String(100), default='male')
    voice_bn = db.Column(db.String(100), default='male')
    home_collection_json = db.Column(JSON, nullable=False)
    hours_json = db.Column(JSON, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    tests = db.relationship('Test', backref='tenant', lazy=True)
    packages = db.relationship('Package', backref='tenant', lazy=True)
    slots = db.relationship('Slot', backref='tenant', lazy=True)
    patients = db.relationship('Patient', backref='tenant', lazy=True)
    bookings = db.relationship('Booking', backref='tenant', lazy=True)
    call_logs = db.relationship('CallLog', backref='tenant', lazy=True)
    leads = db.relationship('Lead', backref='tenant', lazy=True)


class Test(db.Model):
    __tablename__ = 'tests'
    __table_args__ = (
        Index('idx_tenant_code', 'tenant_id', 'code'),
        Index('idx_service_type', 'service_type'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    code = db.Column(db.String(50), nullable=False)
    name_en = db.Column(db.String(255), nullable=False)
    name_hi = db.Column(db.String(255), nullable=False)
    name_bn = db.Column(db.String(255), nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    sample_type = db.Column(db.String(100), nullable=False)
    fasting_hours = db.Column(db.Integer, default=0)
    prep_en = db.Column(db.Text)
    prep_hi = db.Column(db.Text)
    prep_bn = db.Column(db.Text)
    tat_hours = db.Column(db.Integer, default=24)
    home_ok = db.Column(db.Boolean, default=True)
    service_type = db.Column(db.Enum('pathology', 'radiology', 'imaging', 'general_info', 'other'), default='pathology')
    description_en = db.Column(db.Text, default='')
    description_hi = db.Column(db.Text, default='')
    description_bn = db.Column(db.Text, default='')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    aliases = db.relationship('TestAlias', backref='test', lazy=True, cascade='all, delete-orphan')
    relations = db.relationship('TestRelation', foreign_keys='TestRelation.test_id', backref='test', lazy=True)
    related_tests = db.relationship('TestRelation', foreign_keys='TestRelation.related_test_id', backref='related', lazy=True)
    booking_items = db.relationship('BookingItem', backref='test', lazy=True)


class TestAlias(db.Model):
    __tablename__ = 'test_aliases'
    __table_args__ = (
        Index('idx_alias', 'alias', 'lang'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=False)
    alias = db.Column(db.String(255), nullable=False)
    lang = db.Column(db.Enum('en', 'hi', 'bn'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class TestRelation(db.Model):
    __tablename__ = 'test_relations'
    
    id = db.Column(db.Integer, primary_key=True)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=False)
    related_test_id = db.Column(db.Integer, db.ForeignKey('tests.id'), nullable=False)
    relation_type = db.Column(db.String(50), nullable=False)
    sort = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Package(db.Model):
    __tablename__ = 'packages'
    __table_args__ = (
        Index('idx_tenant_code', 'tenant_id', 'code'),
        Index('idx_service_type', 'service_type'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    code = db.Column(db.String(50), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    recommended_en = db.Column(db.Text, nullable=False)
    recommended_hi = db.Column(db.Text, nullable=False)
    recommended_bn = db.Column(db.Text, nullable=False)
    min_age = db.Column(db.Integer, default=0)
    max_age = db.Column(db.Integer, default=150)
    desc_en = db.Column(db.Text)
    desc_hi = db.Column(db.Text)
    desc_bn = db.Column(db.Text)
    service_type = db.Column(db.Enum('pathology', 'radiology', 'imaging', 'general_info', 'other'), default='pathology')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    items = db.relationship('PackageItem', backref='package', lazy=True, cascade='all, delete-orphan')
    booking_items = db.relationship('BookingItem', backref='package', lazy=True)


class PackageItem(db.Model):
    __tablename__ = 'package_items'
    __table_args__ = (
        Index('idx_package_id', 'package_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'), nullable=False)
    item_name_en = db.Column(db.String(255), nullable=False)
    item_name_hi = db.Column(db.String(255), nullable=False)
    item_name_bn = db.Column(db.String(255), nullable=False)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'))
    item_type = db.Column(db.Enum('blood', 'imaging', 'consult'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Slot(db.Model):
    __tablename__ = 'slots'
    __table_args__ = (
        Index('idx_tenant_date', 'tenant_id', 'date'),
        Index('idx_slot_availability', 'tenant_id', 'date', 'booked', 'capacity'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    date = db.Column(db.Date, nullable=False)
    start = db.Column(db.Time, nullable=False)
    end = db.Column(db.Time, nullable=False)
    mode = db.Column(db.Enum('center', 'home'), nullable=False)
    capacity = db.Column(db.Integer, nullable=False)
    booked = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    bookings = db.relationship('Booking', backref='slot', lazy=True)


class Patient(db.Model):
    __tablename__ = 'patients'
    __table_args__ = (
        Index('idx_mobile', 'mobile_e164'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    uhid = db.Column(db.String(50), nullable=False)
    name = db.Column(db.String(255), nullable=False)
    mobile_e164 = db.Column(db.String(20), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.Enum('M', 'F', 'O'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    bookings = db.relationship('Booking', backref='patient', lazy=True)


class Booking(db.Model):
    __tablename__ = 'bookings'
    __table_args__ = (
        Index('idx_call_id', 'call_id'),
        Index('idx_tenant_status', 'tenant_id', 'status'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    booking_ref = db.Column(db.String(50), nullable=False, unique=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'))
    mode = db.Column(db.Enum('center', 'home'), nullable=False)
    address = db.Column(db.String(500))
    pin = db.Column(db.String(10))
    slot_id = db.Column(db.Integer, db.ForeignKey('slots.id'), nullable=False)
    status = db.Column(db.Enum('pending', 'confirmed', 'completed', 'cancelled'), default='pending')
    total = db.Column(db.Numeric(10, 2), nullable=False)
    call_id = db.Column(db.String(50), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    items = db.relationship('BookingItem', backref='booking', lazy=True, cascade='all, delete-orphan')


class BookingItem(db.Model):
    __tablename__ = 'booking_items'
    __table_args__ = (
        Index('idx_booking_id', 'booking_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'), nullable=False)
    test_id = db.Column(db.Integer, db.ForeignKey('tests.id'))
    package_id = db.Column(db.Integer, db.ForeignKey('packages.id'))
    price = db.Column(db.Numeric(10, 2), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class CallLog(db.Model):
    __tablename__ = 'call_logs'
    __table_args__ = (
        Index('idx_call_id', 'call_id'),
        Index('idx_tenant_time', 'tenant_id', 'start_time'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    call_id = db.Column(db.String(50), nullable=False, unique=True)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'))
    did = db.Column(db.String(20), nullable=False)
    language = db.Column(db.Enum('en', 'hi', 'bn'), nullable=False)
    status = db.Column(db.Enum('ongoing', 'completed', 'failed'), default='ongoing')
    booking_id = db.Column(db.Integer, db.ForeignKey('bookings.id'))
    start_time = db.Column(db.DateTime, default=datetime.utcnow)
    end_time = db.Column(db.DateTime)
    duration_seconds = db.Column(db.Integer)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    turns = db.relationship('CallTurn', backref='call_log', lazy=True, cascade='all, delete-orphan')


class CallTurn(db.Model):
    __tablename__ = 'call_turns'
    __table_args__ = (
        Index('idx_call_id', 'call_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    call_id = db.Column(db.String(50), db.ForeignKey('call_logs.call_id'), nullable=False)
    turn_number = db.Column(db.Integer, nullable=False)
    caller_text = db.Column(db.Text, nullable=False)
    caller_language = db.Column(db.Enum('en', 'hi', 'bn'), nullable=False)
    query_type = db.Column(db.String(50), nullable=False)
    agent_text = db.Column(db.Text, nullable=False)
    agent_language = db.Column(db.Enum('en', 'hi', 'bn'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Lead(db.Model):
    __tablename__ = 'leads'
    __table_args__ = (
        Index('idx_tenant_status', 'tenant_id', 'status'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    call_id = db.Column(db.String(50), db.ForeignKey('call_logs.call_id'), nullable=False)
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)
    mobile_e164 = db.Column(db.String(20))
    name = db.Column(db.String(255))
    query_text = db.Column(db.Text)
    escalation_reason = db.Column(db.String(255))
    status = db.Column(db.String(50), default='new')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Escalation(db.Model):
    __tablename__ = 'escalations'
    __table_args__ = (
        Index('idx_call_id', 'call_id'),
    )
    
    id = db.Column(db.Integer, primary_key=True)
    call_id = db.Column(db.String(50), db.ForeignKey('call_logs.call_id'), nullable=False)
    reason = db.Column(db.String(255), nullable=False)
    escalated_to = db.Column(db.String(100))
    status = db.Column(db.String(50), default='pending')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class ConversationHistory(db.Model):
    """
    Stores comprehensive conversation history with NLP analysis
    for each call session including sentiment, intent, and extracted data
    """
    __tablename__ = 'conversation_history'
    __table_args__ = (
        Index('idx_uuid', 'uuid'),
        Index('idx_dnid', 'dnid'),
        Index('idx_userid', 'userid'),
        Index('idx_tenant_id', 'tenant_id'),  # 🔥 Explicit tenant filtering
        Index('idx_campid', 'campid'),
        Index('idx_caller_number', 'caller_number'),
        Index('idx_call_id', 'call_id'),
        Index('idx_detected_intent', 'detected_intent'),
        Index('idx_sentiment', 'sentiment'),
        Index('idx_product_of_interest', 'product_of_interest'),
        Index('idx_customer_email', 'customer_email'),
        Index('idx_priority', 'priority'),
        Index('idx_action_required', 'action_required'),
        Index('idx_dominant_sentiment', 'dominant_sentiment'),
        Index('idx_transfer_timestamp', 'transfer_timestamp'),
        Index('idx_created_at', 'created_at'),
        Index('idx_dnid_created', 'dnid', 'created_at'),
        Index('idx_call_id_created', 'call_id', 'created_at'),
        Index('idx_customer_phone_created', 'customer_phone', 'created_at'),
        Index('idx_tenant_dnid_created', 'tenant_id', 'dnid', 'created_at'),  # 🔥 Composite index for tenant filtering
    )
    
    # Primary & Unique Identifiers
    id = db.Column(db.BigInteger, primary_key=True)
    uuid = db.Column(db.String(100), nullable=False, unique=True, default=lambda: str(__import__('uuid').uuid4()))
    
    # 🔥 TENANT ISOLATION
    tenant_id = db.Column(db.Integer, db.ForeignKey('tenants.id'), nullable=False)  # Tenant identifier for data isolation
    
    # Call Metadata
    dnid = db.Column(db.String(20), nullable=False)  # DID/Phone number called
    userid = db.Column(db.Integer, nullable=False)  # User/Agent ID
    campid = db.Column(db.Integer, nullable=False)  # Campaign ID
    caller_number = db.Column(db.String(30), nullable=False)  # Caller's phone number
    call_id = db.Column(db.String(100))  # Unique call identifier
    
    # Conversation Content
    conversation_text = db.Column(db.Text, nullable=False)  # Full conversation transcript
    
    # Call Timing
    call_duration = db.Column(db.Integer, default=0)  # Duration in seconds
    call_arrived_time = db.Column(db.DateTime, nullable=False)  # When call arrived
    call_start_time = db.Column(db.DateTime)  # When call started
    call_end_time = db.Column(db.DateTime)  # When call ended
    created_at = db.Column(db.DateTime, default=datetime.utcnow)  # Record creation time
    
    # NLP Analysis - Intent
    detected_intent = db.Column(db.String(100))  # Detected customer intent
    intent_confidence = db.Column(db.Float, default=0.0)  # Confidence score 0-1
    key_intents = db.Column(db.Text)  # JSON array of intents
    
    # NLP Analysis - Language & Sentiment
    detected_language = db.Column(db.String(20))  # Detected language (en, hi, bn)
    sentiment = db.Column(db.String(50))  # Sentiment per turn (positive, negative, neutral)
    dominant_sentiment = db.Column(db.String(50))  # Overall conversation sentiment
    
    # NLP Analysis - Extracted Data
    extracted_slots = db.Column(db.Text)  # JSON of extracted entities/slots
    
    # Customer Information
    customer_name = db.Column(db.String(255))
    customer_company = db.Column(db.String(255))
    customer_phone = db.Column(db.String(20))
    customer_email = db.Column(db.String(255))
    
    # Business Data
    product_of_interest = db.Column(db.String(100))  # Product/Service mentioned
    priority = db.Column(db.String(20))  # Priority level (high, medium, low)
    
    # Conversation Statistics
    total_turns = db.Column(db.Integer, default=0)  # Total conversation turns
    total_customer_messages = db.Column(db.Integer, default=0)  # Customer message count
    total_priya_messages = db.Column(db.Integer, default=0)  # Agent message count
    
    # Action & Follow-up
    action_required = db.Column(db.String(100))  # Action needed (callback, escalate, etc.)
    transfer_timestamp = db.Column(db.DateTime)  # When call was transferred
    speaker = db.Column(db.String(50))  # TTS voice used (Priya, Meera, Veer, etc.)
    
    def to_dict(self):
        """Convert model to dictionary"""
        return {
            'id': self.id,
            'uuid': self.uuid,
            'dnid': self.dnid,
            'userid': self.userid,
            'campid': self.campid,
            'caller_number': self.caller_number,
            'call_id': self.call_id,
            'conversation_text': self.conversation_text,
            'call_duration': self.call_duration,
            'call_arrived_time': self.call_arrived_time.isoformat() if self.call_arrived_time else None,
            'call_start_time': self.call_start_time.isoformat() if self.call_start_time else None,
            'call_end_time': self.call_end_time.isoformat() if self.call_end_time else None,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'detected_intent': self.detected_intent,
            'detected_language': self.detected_language,
            'intent_confidence': self.intent_confidence,
            'sentiment': self.sentiment,
            'extracted_slots': self.extracted_slots,
            'key_intents': self.key_intents,
            'customer_name': self.customer_name,
            'customer_company': self.customer_company,
            'customer_phone': self.customer_phone,
            'customer_email': self.customer_email,
            'product_of_interest': self.product_of_interest,
            'priority': self.priority,
            'total_turns': self.total_turns,
            'total_customer_messages': self.total_customer_messages,
            'total_priya_messages': self.total_priya_messages,
            'dominant_sentiment': self.dominant_sentiment,
            'action_required': self.action_required,
            'transfer_timestamp': self.transfer_timestamp.isoformat() if self.transfer_timestamp else None,
            'speaker': self.speaker,
        }
    
    def __repr__(self):
        return f"<ConversationHistory(uuid={self.uuid}, call_id={self.call_id}, intent={self.detected_intent})>"
