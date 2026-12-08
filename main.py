"""
Blood Test Voice Agent Backend - Main Entry Point
"""

from src.app import app

if __name__ == '__main__':
    app.run(debug=True, port=5000, host='127.0.0.1')
