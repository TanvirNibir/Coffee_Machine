"""Entry point: `python run.py` for a single shop computer, `run:app` for gunicorn."""
import os

from app import create_app

app = create_app()

if __name__ == '__main__':
    from app.database import prepare_database

    with app.app_context():
        prepare_database()

    app.run(
        host='0.0.0.0',
        # 8080 avoids macOS AirPlay Receiver on 5000
        port=int(os.environ.get('PORT', 8080)),
        debug=os.environ.get('FLASK_DEBUG', 'False').lower() == 'true',
    )
