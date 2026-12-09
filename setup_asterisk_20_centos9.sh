#!/bin/bash

#################################################################################
# Asterisk 20+ Setup Script for CentOS 9 with G.722 Codec Support
# 
# This script configures Asterisk 20+ for high-quality voice calls with G.722
# wideband codec support. Optimized for the Apollo Healthcare AI Agent.
#
# Usage: sudo bash setup_asterisk_20_centos9.sh
#################################################################################

set -e  # Exit on error

ASTERISK_VERSION="20.2.0"  # Latest Asterisk 20 LTS
ASTERISK_USER="asterisk"
ASTERISK_GROUP="asterisk"
ASTERISK_HOME="/var/lib/asterisk"

echo "================================"
echo "🔧 Asterisk 20+ Setup for CentOS 9"
echo "================================"
echo ""

#################################################################################
# 1. SYSTEM PREREQUISITES
#################################################################################

echo "📦 Step 1: Installing system prerequisites..."

sudo yum update -y
sudo yum groupinstall -y "Development Tools"

sudo yum install -y \
    wget \
    curl \
    git \
    libxml2-devel \
    libxslt-devel \
    sqlite-devel \
    openssl-devel \
    ncurses-devel \
    libcurl-devel \
    libuuid-devel \
    lua-devel \
    libsrtp-devel \
    libsrtp2-devel \
    jansson-devel \
    libical-devel \
    libpq-devel \
    unixODBC-devel \
    gmime-devel \
    libspandsp-devel \
    opus-devel \
    pjproject-devel \
    dahdi-linux-devel \
    dahdi-tools-devel \
    libss7-devel

echo "✅ Prerequisites installed"
echo ""

#################################################################################
# 2. DOWNLOAD AND COMPILE ASTERISK
#################################################################################

echo "📥 Step 2: Downloading Asterisk ${ASTERISK_VERSION}..."

cd /usr/src

# Download Asterisk source
wget -q https://downloads.asterisk.org/pub/telephony/asterisk/asterisk-${ASTERISK_VERSION}.tar.gz

echo "✅ Downloaded Asterisk ${ASTERISK_VERSION}"
echo ""

echo "🔨 Step 3: Compiling Asterisk..."

# Extract
tar xzf asterisk-${ASTERISK_VERSION}.tar.gz
cd asterisk-${ASTERISK_VERSION}

# Configure with important options
./configure \
    --with-pjproject-bundled \
    --with-libxml2 \
    --with-libxslt \
    --with-sqlite3 \
    --with-openssl \
    --with-ncurses \
    --with-libcurl \
    --with-uuid \
    --with-lua \
    --with-srtp \
    --with-jansson \
    --with-libical \
    --with-pgsql \
    --with-odbc \
    --with-gmime \
    --with-spandsp \
    --with-opus \
    --with-dahdi \
    --with-libss7

# Build
make menuselect.makeopts

# Enable codec modules (critical for G.722 support)
echo "🎙️ Enabling G.722 and other codec modules..."
./menuselect/menuselect \
    --enable-codec_g722 \
    --enable-codec_ulaw \
    --enable-codec_alaw \
    --enable-codec_slin16 \
    --enable-codec_opus \
    --enable-formats_wav \
    menuselect.makeopts

# Compile and install
make -j$(nproc)
make install
make samples
make config

echo "✅ Asterisk ${ASTERISK_VERSION} compiled and installed"
echo ""

#################################################################################
# 3. CREATE ASTERISK USER AND PERMISSIONS
#################################################################################

echo "👤 Step 4: Setting up Asterisk user..."

# Create Asterisk user if not exists
if ! id "${ASTERISK_USER}" &>/dev/null; then
    useradd -r -s /sbin/nologin -d ${ASTERISK_HOME} ${ASTERISK_USER}
    echo "✅ Created ${ASTERISK_USER} user"
else
    echo "ℹ️  ${ASTERISK_USER} user already exists"
fi

# Set permissions
chown -R ${ASTERISK_USER}:${ASTERISK_GROUP} /etc/asterisk
chown -R ${ASTERISK_USER}:${ASTERISK_GROUP} /var/lib/asterisk
chown -R ${ASTERISK_USER}:${ASTERISK_GROUP} /var/log/asterisk
chown -R ${ASTERISK_USER}:${ASTERISK_GROUP} /var/spool/asterisk
chown -R ${ASTERISK_USER}:${ASTERISK_GROUP} /var/run/asterisk

echo "✅ Permissions set"
echo ""

#################################################################################
# 4. CONFIGURE ASTERISK FOR G.722 CODEC
#################################################################################

echo "🎙️ Step 5: Configuring G.722 codec support..."

# Backup original configs
cp /etc/asterisk/pjsip.conf /etc/asterisk/pjsip.conf.backup
cp /etc/asterisk/sip.conf /etc/asterisk/sip.conf.backup 2>/dev/null || true

# Create ARI configuration
cat > /etc/asterisk/ari.conf << 'EOF'
[general]
enabled=yes
pretty=yes
auth_realm=Asterisk

[ai-stasis-app]
type=application_data

[ai-stasis-websocket]
type=websocket_client
EOF

# Update pjsip.conf for G.722 codec support
cat > /etc/asterisk/pjsip.conf << 'EOF'
[global]
debug=no
max_initial_qualify_time=0
user_agent=Asterisk AI Agent

[transport-ip]
type=transport
protocol=udp
bind=0.0.0.0:5060
permit=0.0.0.0/0

[ai-aor]
type=aor
max_contacts=5

[ai-auth]
type=auth
auth_type=userpass
username=ai-agent-user
password=ai_secure_password

[ai-endpoint]
type=endpoint
aors=ai-aor
auth=ai-auth
context=ai-context
transport=transport-ip

; Codec negotiation - G.722 FIRST (primary)
; This ensures high-quality wideband audio
disallow=all
allow=g722       ; Primary: Wideband (16kHz) - BEST QUALITY
allow=opus       ; Alternative: Modern codec (if available)
allow=ulaw       ; Fallback: Legacy (8kHz) - Universal
allow=alaw       ; Fallback: European standard (8kHz)

; RTP settings for optimal performance
rtp_timeout=0
rtp_keepalive=0
media_type=audio

EOF

echo "✅ G.722 codec configured"
echo ""

#################################################################################
# 5. CONFIGURE DIALPLAN FOR AI AGENT
#################################################################################

echo "📋 Step 6: Creating AI agent dialplan..."

cat > /etc/asterisk/extensions_ai.conf << 'EOF'
[ai-context]
exten => ai,1,Verbose(1,=== AI Agent Incoming Call ===)
exten => ai,n,Noop(Channel: ${CHANNEL(name)})
exten => ai,n,Noop(Caller: ${CALLERID(all)})

; Stasis app for ARI-based AI agent
exten => ai,n,Stasis(Health_STS)
exten => ai,n,Hangup()

; Fallback if Stasis fails
exten => ai,101,VoiceMail(ai@default)
exten => ai,102,Hangup()

; Catch-all for other extensions
exten => _X.,1,Verbose(1,Extension ${EXTEN} not found)
exten => _X.,n,Playback(invalid)
exten => _X.,n,Hangup()
EOF

# Include the AI dialplan in extensions.conf
if ! grep -q "^#include extensions_ai" /etc/asterisk/extensions.conf; then
    echo "#include extensions_ai.conf" >> /etc/asterisk/extensions.conf
fi

echo "✅ AI agent dialplan configured"
echo ""

#################################################################################
# 6. ENABLE SYSTEMD SERVICE
#################################################################################

echo "🚀 Step 7: Enabling Asterisk as systemd service..."

# Check if service exists, if not create it
if [ ! -f /etc/systemd/system/asterisk.service ]; then
    cat > /etc/systemd/system/asterisk.service << 'EOF'
[Unit]
Description=Asterisk PBX and telephony daemon
Documentation=man:asterisk(8)
After=network.target syslog.target

[Service]
Type=forking
ExecStart=/usr/sbin/asterisk -f
ExecStop=/usr/sbin/asterisk -rx "core stop graceful"
ExecReload=/usr/sbin/asterisk -rx "module reload"
User=asterisk
Group=asterisk
StandardOutput=null
StandardError=null
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    echo "✅ Created asterisk.service"
fi

# Enable service on boot
systemctl enable asterisk

echo "✅ Asterisk service enabled"
echo ""

#################################################################################
# 7. VERIFY CODEC SUPPORT
#################################################################################

echo "✔️ Step 8: Verifying codec support..."

# Start Asterisk
systemctl start asterisk

# Wait for startup
sleep 3

# Check if g722 codec is available
if asterisk -rx "core show codecs" | grep -q "g722"; then
    echo "✅ G.722 codec is available"
else
    echo "⚠️  G.722 codec not found - may need to rebuild"
fi

# Display available codecs
echo ""
echo "Available audio codecs:"
asterisk -rx "core show codecs" | grep -E "audio|g722|ulaw|alaw|opus"

echo ""

#################################################################################
# 8. SHOW CONFIGURATION SUMMARY
#################################################################################

echo "================================"
echo "✅ Asterisk 20+ Setup Complete!"
echo "================================"
echo ""
echo "📊 Configuration Summary:"
echo "   Version: Asterisk ${ASTERISK_VERSION}"
echo "   Location: /etc/asterisk/"
echo "   User: ${ASTERISK_USER}"
echo "   Service: asterisk (systemctl)"
echo ""
echo "🎙️ Codec Configuration:"
echo "   Primary: G.722 (Wideband, 16kHz)"
echo "   Fallback 1: OPUS (Modern)"
echo "   Fallback 2: ULAW (Legacy)"
echo "   Fallback 3: ALAW (European)"
echo ""
echo "📝 Important Files:"
echo "   Config: /etc/asterisk/pjsip.conf"
echo "   Dialplan: /etc/asterisk/extensions_ai.conf"
echo "   Logs: /var/log/asterisk/"
echo ""
echo "🚀 Manage Asterisk:"
echo "   Start:   systemctl start asterisk"
echo "   Stop:    systemctl stop asterisk"
echo "   Restart: systemctl restart asterisk"
echo "   Status:  systemctl status asterisk"
echo ""
echo "🔍 Monitor Asterisk:"
echo "   asterisk -rx 'core show channels verbose'"
echo "   asterisk -rx 'core show codecs'"
echo "   tail -f /var/log/asterisk/messages"
echo ""
echo "📚 Documentation:"
echo "   See ASTERISK_20_CODEC_SETUP.md for detailed codec information"
echo ""

exit 0
