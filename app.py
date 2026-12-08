"""W3Schools / Gunicorn entry point: app:app. Release 2026-12-08.1.

Replace this entry point alongside application.py when deploying a backend update.
The running Python process must restart to load the replacement modules.
"""
import os
from application import create_app

app = create_app()

if __name__ == '__main__':
    app.run(host=os.environ.get('HOST', '0.0.0.0'), port=int(os.environ.get('PORT', '3000')), debug=False)
