"""The ingest pipeline: PDFs in, a Paper tree and chunks out.

Stages run in this order and each one only speaks the types in models.py:

    discover -> extract -> clean -> segment -> mark-scheme parser -> link -> figures -> chunk

Nothing here imports the vector store or the LLM, so the whole pipeline can be
tested against the synthetic ground truth with no model and no network.
"""
