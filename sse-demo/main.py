"""
main.py
-------
Application entry point.

Run locally:
    python main.py

Or via uvicorn directly:
    uvicorn main:app --host 0.0.0.0 --port 8000 --reload
"""

import uvicorn

from app.app import create_app
from app.core.settings import settings

app = create_app()

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.app_env == "development",
        log_level=settings.log_level,
    )
