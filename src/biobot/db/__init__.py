"""Chats, messages, feedback, corrections and eval runs.

repo.py is the only module in the project that issues SQL. The routes, the tutor and
the retriever call it; none of them opens the database itself. That is what keeps the
swap from SQLite to anything else a change in one file, and what makes "every row has a
user_id" a rule that can actually be enforced.
"""
from .repo import Repo, get_repo

__all__ = ["Repo", "get_repo"]
