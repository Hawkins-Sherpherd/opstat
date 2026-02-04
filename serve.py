"""Serve the Flask `app` using Waitress WSGI server.

Usage:
  python serve.py

Environment variables:
  OPSTAT_HOST - host to bind (default: 0.0.0.0)
  OPSTAT_PORT - port to bind (default: 5000)
"""
import os
import logging
from waitress import serve

try:
    # Import the Flask app object from app.py
    from app import app
except Exception as e:
    raise SystemExit(f"Failed to import app: {e}")


def main():
    host = os.environ.get('OPSTAT_HOST', '0.0.0.0')
    port = int(os.environ.get('OPSTAT_PORT', '5000'))
    print(f"Starting Waitress on {host}:{port} ...")
    serve(app, host=host, port=port)


if __name__ == '__main__':
    logging.info('This message indicates a new run.')
    main()
