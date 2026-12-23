"""Texts by evaluation question (docs/SPEC_PHASE3.md, section 6).

A text has five sections. Rules write "How sure we are" and "What cannot be concluded"; a local model may word
the three others, inside a frame, and PoliSight writes them itself when there is no model or when what it
wrote was refused. Nothing here opens a connection: the requests are in `llm/readings.py`.
"""
