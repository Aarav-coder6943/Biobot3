"""Mark-scheme parsers: one per layout, over a shared table finder.

The three sciences do not share a notation. Biology ends a creditable point with a
semicolon and rules on alternatives with A / I / R; chemistry puts a tick on each point
and a Guidance column beside it; physics writes the marks as codes (C1, M1, A1, B1)
whose digits are the marks. Multiple choice is a grid of keys and nothing else.

base.py finds the table and hands over rows. It does not interpret a single ';', tick or
code: that is each parser's job, and collapsing them back into one grammar is how the
examiner notation -- which is the product -- gets lost.
"""
from .base import MsRows, RawRow, find_rows
from .router import parse_mark_scheme

__all__ = ["MsRows", "RawRow", "find_rows", "parse_mark_scheme"]
