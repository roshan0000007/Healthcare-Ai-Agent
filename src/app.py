"""
Flask application - Main backend API for Blood Test Voice Agent
"""

from flask import Flask, request, jsonify
from src.models import db, Tenant, Test, Package, Booking, CallLog, CallTurn, Lead
from src.config import SQLALCHEMY_DATABASE_URI, SQLALCHEMY_TRACK_MODIFICATIONS, DEMO_MODE, _DB_ENCODING_OK
from src.agent_core import TenantResolver, CallStateManager, BookingEngine
from src.llm.orchestrator import ConversationManager
from src.vector_db import VectorDatabase
import logging
import asyncio
from datetime import datetime
from uuid import uuid4
import json

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Flask app
app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = SQLALCHEMY_DATABASE_URI
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = SQLALCHEMY_TRACK_MODIFICATIONS

# Check DB encoding at startup
if _DB_ENCODING_OK:
    logger.info("✓ DB password encoding: OK")
else:
    logger.error("✗ DB password encoding: FAILED - URI validation error")

# Initialize database
db.init_app(app)

with app.app_context():
    db.create_all()
    logger.info("✓ Database initialized")
    # Note: VectorDatabase.initialize_collections() commented out - methods not available in this deployment
    # VectorDatabase.initialize_collections()
    
    # 🔥 Initialize Google Sheets with 8-column headers on startup
    try:
        from src.services.google_sheets_booking_exporter import GoogleSheetsBookingExporter
        logger.info("[AppInit] 🌐 Initializing Google Sheets...")
        GoogleSheetsBookingExporter.initialize_sheet_headers()
        logger.info("[AppInit] ✅ Google Sheets headers initialized")
    except Exception as e:
        logger.warning(f"[AppInit] ⚠️  Could not initialize Google Sheets headers: {e}")
    
    # 🔗 CRM push config check - a missing CRM_API_URL otherwise only shows up after a booking
    try:
        from src import config as _cfg
        if not getattr(_cfg, 'CRM_ENABLED', False):
            logger.warning("[AppInit] ⚠️  CRM push DISABLED (CRM_ENABLED=false) - bookings will not reach the CRM")
        elif not getattr(_cfg, 'CRM_API_URL', ''):
            logger.error("[AppInit] ❌ CRM_API_URL missing in .env - completed bookings will NOT be pushed to the CRM")
        else:
            logger.info(f"[AppInit] ✅ CRM push enabled → {_cfg.CRM_API_URL.split('/direct/')[0]}/direct/*** "
                        f"(statusId={_cfg.CRM_STATUS_ID[:8]}…, sourceId={_cfg.CRM_SOURCE_ID[:8]}…)")
    except Exception as e:
        logger.warning(f"[AppInit] ⚠️  Could not check CRM config: {e}")


# ============================================================================
# Root Endpoint
# ============================================================================

@app.route('/', methods=['GET'])
def root():
    """Root endpoint - API health and status"""
    return jsonify({
        'service': 'Apollo Healthcare Voice Agent',
        'status': 'running',
        'version': '1.0.0',
        'timestamp': datetime.utcnow().isoformat(),
        'endpoints': {
            'health': '/health',
            'api_docs': 'See API_TEST_GUIDE.md'
        }
    }), 200


# ============================================================================
# Call Management Endpoints
# ============================================================================

@app.route('/api/call/initiate', methods=['POST'])
def initiate_call():
    """Initiate a call"""
    try:
        data = request.json
        did = data.get('did')
        
        # Resolve tenant from DID
        tenant = TenantResolver.resolve_by_did(did)
        if not tenant:
            return jsonify({'error': 'Tenant not found for DID'}), 404
        
        call_id = str(uuid4())
        
        # Create call log
        call_log = CallLog(
            call_id=call_id,
            tenant_id=tenant.id,
            did=did,
            language='en',
            status='ongoing',
        )
        
        db.session.add(call_log)
        db.session.commit()
        
        # Initialize call state in Redis
        CallStateManager.initialize_call_state(call_id, tenant.id, did)
        
        # Get greeting
        tenant_config = TenantResolver.get_tenant_config(tenant.id)
        greeting = tenant_config['greetings']['en']
        
        logger.info(f"Call initiated: {call_id} for tenant {tenant.name}")
        
        return jsonify({
            'call_id': call_id,
            'tenant_id': tenant.id,
            'tenant_name': tenant.name,
            'greeting': greeting,
        }), 200
    
    except Exception as e:
        logger.error(f"Error initiating call: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/call/<call_id>/process', methods=['POST'])
def process_turn(call_id):
    """Process a turn in the call"""
    try:
        data = request.json
        caller_text = data.get('text', '')
        language = data.get('language', 'en')
        
        # Get call log
        call_log = CallLog.query.filter_by(call_id=call_id).first()
        if not call_log:
            return jsonify({'error': 'Call not found'}), 404
        
        # 🔥 CRITICAL: Get LOCKED language from call session (set via DTMF)
        # This ensures all responses match customer's language choice
        from src.agent_core import LanguageManager
        
        # Try to get locked language from session first
        locked_language = None
        try:
            session_mgr = CallStateManager.get_session_manager() if hasattr(CallStateManager, 'get_session_manager') else None
            if session_mgr:
                # For synchronous context, try to get from Redis directly
                import redis
                from src.config import REDIS_HOST, REDIS_PORT, REDIS_PASSWORD
                redis_client = redis.Redis(
                    host=REDIS_HOST, 
                    port=REDIS_PORT, 
                    password=REDIS_PASSWORD if REDIS_PASSWORD else None,
                    decode_responses=True
                )
                call_session = redis_client.hgetall(f"call:{call_id}")
                if call_session:
                    locked_language = call_session.get("language_locked")
                    logger.info(f"[API] 🔒 Locked language from session: {locked_language}")
        except:
            pass
        
        # Fallback to LanguageManager if not in session
        if not locked_language:
            locked_language = LanguageManager.get_locked_language(call_id)
            if locked_language:
                logger.info(f"[API] 🔒 Locked language from LanguageManager: {locked_language}")
        
        # Fallback to call_log language if still not found
        if not locked_language:
            locked_language = call_log.language
            logger.info(f"[API] 🔒 Language from call_log: {locked_language}")
        
        # Final fallback to request parameter or default
        if not locked_language:
            locked_language = data.get('language', 'en')
            logger.info(f"[API] 🔒 Language from request: {locked_language}")
        
        # Normalize language code
        language = locked_language
        if language not in ['en', 'hi', 'bn', 'en-IN', 'hi-IN', 'bn-IN']:
            # Map to standard format if needed
            language_map = {
                'english': 'en',
                'hindi': 'hi',
                'bengali': 'bn',
            }
            language = language_map.get(language.lower(), 'en')
        
        logger.info(f"[API] ✅ Using language for response: {language}")
        
        # Update language if provided in request (but log if it differs from locked)
        request_language = data.get('language', language)
        if request_language and request_language != language:
            logger.warning(f"[API] ⚠️ Request language ({request_language}) differs from locked language ({language}), using locked language")
            # Use locked language, ignore request
        
        # Update call_log language if changed
        if call_log.language != language:
            call_log.language = language
        
        # (remaining code)
        
        # Get or initialize conversation history from Redis
        call_state = CallStateManager.get_call_state(call_id)
        conversation_history = json.loads(
            call_state.get('conversation_history', '[]')
        )
        
        # Process message through LLM
        response_text, conversation_history = ConversationManager.process_message(
            call_id=call_id,
            tenant_id=call_log.tenant_id,
            language=language,
            caller_text=caller_text,
            conversation_history=conversation_history,
        )
        
        # Save turn
        turn_number = int(call_state.get('turn_count', 0)) + 1
        
        call_turn = CallTurn(
            call_id=call_id,
            turn_number=turn_number,
            caller_text=caller_text,
            caller_language=language,
            query_type='other',
            agent_text=response_text,
            agent_language=language,
        )
        
        db.session.add(call_turn)
        
        # Save updated state
        CallStateManager.save_turn_state(call_id, [], None)
        
        # Update conversation history in Redis
        import redis
        from src.config import REDIS_HOST, REDIS_PORT, REDIS_PASSWORD
        redis_client = redis.Redis(
            host=REDIS_HOST, 
            port=REDIS_PORT, 
            password=REDIS_PASSWORD if REDIS_PASSWORD else None,
            decode_responses=True
        )
        redis_client.hset(f"call:{call_id}", mapping={
            'conversation_history': json.dumps(conversation_history),
            'turn_count': str(turn_number),
        })
        
        db.session.commit()
        
        logger.info(f"Turn {turn_number} processed for call {call_id}")
        
        return jsonify({
            'response': response_text,
            'turn_number': turn_number,
            'language': language,
        }), 200
    
    except Exception as e:
        logger.error(f"Error processing turn: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/call/<call_id>/end', methods=['POST'])
def end_call(call_id):
    """End a call"""
    try:
        call_log = CallLog.query.filter_by(call_id=call_id).first()
        if not call_log:
            return jsonify({'error': 'Call not found'}), 404
        
        call_log.status = 'completed'
        call_log.end_time = datetime.utcnow()
        
        if call_log.start_time:
            duration = (call_log.end_time - call_log.start_time).total_seconds()
            call_log.duration_seconds = int(duration)
        
        db.session.commit()
        
        logger.info(f"Call ended: {call_id}")
        
        return jsonify({
            'status': 'completed',
            'call_id': call_id,
        }), 200
    
    except Exception as e:
        logger.error(f"Error ending call: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Booking Endpoints
# ============================================================================

@app.route('/api/booking/<booking_id>', methods=['GET'])
def get_booking(booking_id):
    """Get booking details"""
    try:
        booking = Booking.query.get(booking_id)
        if not booking:
            return jsonify({'error': 'Booking not found'}), 404
        
        booking_info = BookingEngine.get_booking_status(booking_id)
        return jsonify(booking_info), 200
    
    except Exception as e:
        logger.error(f"Error fetching booking: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/booking', methods=['POST'])
def create_booking():
    """Create a booking (direct API)"""
    try:
        data = request.json
        
        success, booking_ref, booking_id = BookingEngine.create_booking(
            tenant_id=data.get('tenant_id'),
            call_id=data.get('call_id'),
            test_ids=data.get('test_ids', []),
            package_id=data.get('package_id'),
            patient_id=data.get('patient_id'),
            mode=data.get('mode', 'center'),
            address=data.get('address'),
            pin=data.get('pin'),
            slot_id=data.get('slot_id', 1),
        )
        
        if success:
            return jsonify({
                'success': True,
                'booking_ref': booking_ref,
                'booking_id': booking_id,
            }), 201
        else:
            return jsonify({'error': 'Booking creation failed'}), 400
    
    except Exception as e:
        logger.error(f"Error creating booking: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Tenant Endpoints
# ============================================================================

@app.route('/api/tenants', methods=['GET'])
def list_tenants():
    """List all tenants"""
    try:
        tenants = Tenant.query.all()
        return jsonify([{
            'id': t.id,
            'name': t.name,
            'did': t.did,
        } for t in tenants]), 200
    
    except Exception as e:
        logger.error(f"Error listing tenants: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/tenant/<tenant_id>', methods=['GET'])
def get_tenant_config(tenant_id):
    """Get tenant configuration"""
    try:
        tenant_id = int(tenant_id)
        config = TenantResolver.get_tenant_config(tenant_id)
        
        if not config:
            return jsonify({'error': 'Tenant not found'}), 404
        
        return jsonify(config), 200
    
    except Exception as e:
        logger.error(f"Error fetching tenant config: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Test Endpoints
# ============================================================================

@app.route('/api/tests/<int:tenant_id>', methods=['GET'])
def list_tests(tenant_id):
    """List tests for a tenant"""
    try:
        tests = Test.query.filter_by(tenant_id=tenant_id).all()
        
        return jsonify([{
            'id': t.id,
            'code': t.code,
            'name': t.name_en,
            'price': float(t.price),
            'fasting_hours': t.fasting_hours,
        } for t in tests]), 200
    
    except Exception as e:
        logger.error(f"Error listing tests: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/test/<int:test_id>', methods=['GET'])
def get_test(test_id):
    """Get test details"""
    try:
        test = Test.query.get(test_id)
        if not test:
            return jsonify({'error': 'Test not found'}), 404
        
        return jsonify({
            'id': test.id,
            'code': test.code,
            'name': {
                'en': test.name_en,
                'hi': test.name_hi,
                'bn': test.name_bn,
            },
            'price': float(test.price),
            'fasting_hours': test.fasting_hours,
            'tat_hours': test.tat_hours,
            'home_ok': test.home_ok,
        }), 200
    
    except Exception as e:
        logger.error(f"Error fetching test: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Package Endpoints
# ============================================================================

@app.route('/api/packages/<int:tenant_id>', methods=['GET'])
def list_packages(tenant_id):
    """List packages for a tenant"""
    try:
        packages = Package.query.filter_by(tenant_id=tenant_id).all()
        
        return jsonify([{
            'id': p.id,
            'code': p.code,
            'name': p.name,
            'price': float(p.price),
        } for p in packages]), 200
    
    except Exception as e:
        logger.error(f"Error listing packages: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/package/<int:package_id>', methods=['GET'])
def get_package(package_id):
    """Get package details"""
    try:
        package = Package.query.get(package_id)
        if not package:
            return jsonify({'error': 'Package not found'}), 404
        
        return jsonify({
            'id': package.id,
            'code': package.code,
            'name': package.name,
            'price': float(package.price),
            'recommended': {
                'en': package.recommended_en,
                'hi': package.recommended_hi,
                'bn': package.recommended_bn,
            },
            'description': {
                'en': package.desc_en,
                'hi': package.desc_hi,
                'bn': package.desc_bn,
            },
        }), 200
    
    except Exception as e:
        logger.error(f"Error fetching package: {e}")
        return jsonify({'error': str(e)}), 500


# ============================================================================
# Health Check
# ============================================================================

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
    }), 200


# ============================================================================
# Error Handlers
# ============================================================================

@app.errorhandler(404)
def not_found(error):
    return jsonify({'error': 'Not found'}), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return jsonify({'error': 'Internal server error'}), 500


if __name__ == '__main__':
    app.run(debug=True, port=8118)
