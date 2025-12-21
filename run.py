"""
Application entry point for the Coffee Machine web application.
"""
from app import create_app
import os

app = create_app()

if __name__ == '__main__':
    # Development server configuration
    debug_mode = os.environ.get('FLASK_DEBUG', 'False').lower() == 'true'
    # Default to 8080 to avoid conflicts with macOS AirPlay Receiver on port 5000
    port = int(os.environ.get('PORT', 8080))
    
    app.run(
        host='0.0.0.0',
        port=port,
        debug=debug_mode
    )

