"""
Pytest configuration for Apollo Healthcare AI Voice Agent.
Sets up Python path and fixtures for all tests.
"""

import sys
import os

# Add the workspace root to Python path so 'src' module can be imported
workspace_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if workspace_root not in sys.path:
    sys.path.insert(0, workspace_root)

# Suppress asyncio warnings in tests
import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning, module="asyncio")
