#!/usr/bin/env python3
"""Entry point: python processor.py

The application itself lives in the flight_tracker package; this file stays
put so the documented command and start scripts keep working.
"""
from flight_tracker import config
from flight_tracker.app import create_app

app = create_app()

if __name__ == "__main__":
    # Debug mode exposes the Werkzeug debugger, which allows arbitrary code
    # execution, so it stays off unless FLASK_DEBUG is explicitly set.
    print(f"Flight Tracker on http://{config.HOST}:{config.PORT}")
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
