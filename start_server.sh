#!/bin/sh
python3 -c "
from app import app, db
with app.app_context():
    db.drop_all()
    db.create_all()
"
gunicorn -w 4 -b 0.0.0.0:8000 --preload app:app
