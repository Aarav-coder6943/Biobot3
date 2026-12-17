"""The localhost HTTP layer: FastAPI, server-sent events, and the three web files.

Routes call repo.py for anything stored and the tutor for anything answered. They do
not open the database, the vector store or Ollama themselves -- those are built once at
startup and handed to every request.
"""
