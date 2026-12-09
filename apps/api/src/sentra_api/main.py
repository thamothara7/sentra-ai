"""ASGI entrypoint for uvicorn."""

from sentra_api.api.app import create_app

app = create_app()
