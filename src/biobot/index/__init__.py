"""Chunks in, vectors out, one collection.

chunker.py turns a parsed Paper into one chunk per answerable part, with two texts;
embed.py owns the embedding model and the only truncation in the system; store.py is
the Chroma collection, pinned to the model that built it.
"""
