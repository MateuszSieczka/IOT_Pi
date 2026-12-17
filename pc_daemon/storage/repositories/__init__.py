"""Queries returning detached domain objects, one module per entity.

The caller owns the session and its transaction. Writes are flushed, so ids and constraint errors
appear at once, but never committed here.
"""
