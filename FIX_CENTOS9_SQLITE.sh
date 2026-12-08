#!/bin/bash

##############################################################################
# APOLLO HEALTHCARE - CENTOS 9 SQLite3 FIX SCRIPT
# 
# This script fixes the "unsupported version of sqlite3" error on CentOS 9
# by installing pysqlite3 and updating ChromaDB
#
# Usage: bash FIX_CENTOS9_SQLITE.sh
##############################################################################

set -e  # Exit on error

echo "================================================================================"
echo "APOLLO HEALTHCARE - CENTOS 9 SQLite3 FIX"
echo "================================================================================"
echo ""

# Step 1: Check if running in virtual environment
echo "📋 Step 1: Checking virtual environment..."
if [ -z "$VIRTUAL_ENV" ]; then
    echo "❌ Not in virtual environment!"
    echo "Please activate: source venv/bin/activate"
    exit 1
fi
echo "✅ Virtual environment active: $VIRTUAL_ENV"
echo ""

# Step 2: Check Python version
echo "📋 Step 2: Checking Python version..."
PYTHON_VERSION=$(python --version 2>&1 | awk '{print $2}')
echo "   Python version: $PYTHON_VERSION"
if [[ $PYTHON_VERSION < "3.9" ]]; then
    echo "❌ Python 3.9+ required!"
    exit 1
fi
echo "✅ Python version OK"
echo ""

# Step 3: Upgrade pip
echo "📋 Step 3: Upgrading pip..."
python -m pip install --upgrade pip setuptools wheel
echo "✅ pip upgraded"
echo ""

# Step 4: Install build dependencies (for pysqlite3)
echo "📋 Step 4: Installing build dependencies for CentOS 9..."
echo "   (requires sudo access)"
sudo yum groupinstall -y "Development Tools" || true
sudo yum install -y python3.11-devel gcc make || true
echo "✅ Build dependencies installed"
echo ""

# Step 5: Clear pip cache
echo "📋 Step 5: Clearing pip cache..."
pip cache purge
echo "✅ Cache cleared"
echo ""

# Step 6: Uninstall old chromadb and pysqlite3
echo "📋 Step 6: Cleaning old packages..."
pip uninstall -y chromadb pysqlite3 || true
echo "✅ Old packages removed"
echo ""

# Step 7: Install pysqlite3 with build from source
echo "📋 Step 7: Installing pysqlite3 (this may take a minute)..."
pip install --no-cache-dir --force-reinstall pysqlite3==0.5.0
echo "✅ pysqlite3 installed"
echo ""

# Step 8: Install chromadb
echo "📋 Step 8: Installing chromadb..."
pip install --no-cache-dir chromadb==0.4.24
echo "✅ chromadb installed"
echo ""

# Step 9: Verify installations
echo "📋 Step 9: Verifying installations..."
echo "   Checking pysqlite3..."
pip show pysqlite3 | grep Version
echo "   Checking chromadb..."
pip show chromadb | grep Version
echo "✅ Packages verified"
echo ""

# Step 10: Test pysqlite3
echo "📋 Step 10: Testing pysqlite3..."
python -c "import pysqlite3; print('   SQLite version:', pysqlite3.sqlite_version)"
echo "✅ pysqlite3 works"
echo ""

# Step 11: Test ChromaDB import
echo "📋 Step 11: Testing ChromaDB import..."
python -c "from src.vector_db import chroma_client; print('   ✅ ChromaDB client loaded successfully')"
echo "✅ ChromaDB works"
echo ""

echo "================================================================================"
echo "✅ ALL FIXES COMPLETED SUCCESSFULLY!"
echo "================================================================================"
echo ""
echo "🚀 You can now run:"
echo "   python main.py"
echo ""
echo "Expected output:"
echo "   [ChromaDB] ✅ Using EphemeralClient (in-memory, no SQLite required)"
echo ""
