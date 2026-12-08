#!/bin/bash
# Deploy Asterisk ARI Integration to CentOS 9 Production Server
# Target: /opt/Healthcare/Healthcare-Ai-Agent

set -e

REMOTE_USER="root"
REMOTE_HOST="180.150.251.61"
REMOTE_PATH="/opt/Healthcare/Healthcare-Ai-Agent"
LOCAL_PATH="d:\Apollo Healthcare"  # Windows path - adjust for your system

echo "============================================================"
echo "🚀 Deploying Asterisk ARI Integration to CentOS 9"
echo "============================================================"
echo ""

# Verify files exist locally
echo "✓ Verifying local files..."
if [ ! -f "main.py" ]; then
    echo "❌ main.py not found in current directory"
    exit 1
fi

if [ ! -f "src/transport/asterisk.py" ]; then
    echo "❌ src/transport/asterisk.py not found"
    exit 1
fi

if [ ! -f "src/handlers/ari_event_handler.py" ]; then
    echo "❌ src/handlers/ari_event_handler.py not found"
    exit 1
fi

echo "✅ All local files found"
echo ""

# Backup remote files
echo "💾 Creating backups on remote server..."
ssh $REMOTE_USER@$REMOTE_HOST << 'BACKUP_SCRIPT'
cd /opt/Healthcare/Healthcare-Ai-Agent
BACKUP_TIME=$(date +%s)

cp main.py main.py.backup.$BACKUP_TIME
cp src/transport/asterisk.py src/transport/asterisk.py.backup.$BACKUP_TIME
cp src/handlers/ari_event_handler.py src/handlers/ari_event_handler.py.backup.$BACKUP_TIME

echo "✅ Backups created:"
echo "   - main.py.backup.$BACKUP_TIME"
echo "   - src/transport/asterisk.py.backup.$BACKUP_TIME"
echo "   - src/handlers/ari_event_handler.py.backup.$BACKUP_TIME"
BACKUP_SCRIPT

echo ""

# Deploy files
echo "📤 Deploying updated files..."
scp main.py $REMOTE_USER@$REMOTE_HOST:$REMOTE_PATH/main.py
scp src/transport/asterisk.py $REMOTE_USER@$REMOTE_HOST:$REMOTE_PATH/src/transport/asterisk.py
scp src/handlers/ari_event_handler.py $REMOTE_USER@$REMOTE_HOST:$REMOTE_PATH/src/handlers/ari_event_handler.py

echo "✅ Files deployed successfully"
echo ""

# Restart application
echo "🔄 Restarting application..."
ssh $REMOTE_USER@$REMOTE_HOST << 'RESTART_SCRIPT'
cd /opt/Healthcare/Healthcare-Ai-Agent
source venv/bin/activate

# Kill old process
echo "   Stopping old application..."
pkill -f "python main.py" || true
sleep 2

# Verify process killed
if pgrep -f "python main.py" > /dev/null; then
    echo "   Force killing process..."
    pkill -9 -f "python main.py" || true
    sleep 1
fi

echo "   Starting new application..."
# Start in background and capture output
nohup python main.py > logs/startup.log 2>&1 &
sleep 3

# Verify app started
if pgrep -f "python main.py" > /dev/null; then
    echo "✅ Application started successfully"
else
    echo "❌ Application failed to start - check logs"
    tail -20 logs/startup.log
    exit 1
fi
RESTART_SCRIPT

echo ""

# Verify deployment
echo "🔍 Verifying deployment..."
ssh $REMOTE_USER@$REMOTE_HOST << 'VERIFY_SCRIPT'
cd /opt/Healthcare/Healthcare-Ai-Agent

echo "   Checking logs for successful initialization..."
sleep 5

# Check for handler registration
if grep -q "handlers registered" logs/call_events.log; then
    echo "✅ Event handlers registered"
else
    echo "⚠️  Event handlers not yet registered (may still be initializing)"
fi

# Check for WebSocket connection
if grep -q "ASTERISK-CONNECTION.*WEBSOCKET CONNECTED" logs/call_events.log; then
    echo "✅ WebSocket connected to Asterisk"
else
    echo "⚠️  WebSocket not yet connected (may still be initializing)"
fi

echo ""
echo "📊 Recent log entries:"
tail -15 logs/call_events.log | sed 's/^/   /'
VERIFY_SCRIPT

echo ""
echo "============================================================"
echo "✅ Deployment Complete!"
echo "============================================================"
echo ""
echo "📋 Next Steps:"
echo "   1. Monitor logs: ssh root@180.150.251.61 'tail -f /opt/Healthcare/Healthcare-Ai-Agent/logs/call_events.log'"
echo "   2. Place test call to 7971100726"
echo "   3. Verify call does not hang up after StasisStart"
echo "   4. Check for [CALL-ARRIVAL] and [CALL-HANDLING] logs"
echo ""
echo "🔍 Verification Commands:"
echo "   # Check if app is running"
echo "   ssh root@180.150.251.61 'ps aux | grep python'"
echo ""
echo "   # View startup log"
echo "   ssh root@180.150.251.61 'tail -100 /opt/Healthcare/Healthcare-Ai-Agent/logs/startup.log'"
echo ""
echo "   # Check handler registration"
echo "   ssh root@180.150.251.61 'grep \"handlers registered\" /opt/Healthcare/Healthcare-Ai-Agent/logs/call_events.log'"
echo ""
echo "   # Test incoming call (from Asterisk)"
echo "   asterisk -rvvv"
echo "   # Then dial the extension that routes to Stasis(Health_STS,7971100726)"
echo ""
echo "============================================================"
