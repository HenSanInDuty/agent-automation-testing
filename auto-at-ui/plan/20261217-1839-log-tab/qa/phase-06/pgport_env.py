"""Pytest plugin for QA phase 6, kept outside the product code.

Host port 55437 is a Windows excluded port, so each fixture Postgres is
published on another port. The target port comes from PGPORT_NEW, so several
pytest groups can run at once, each against its own fixture container.
Rewrites 55437 -> PGPORT_NEW in engine URLs and socket connects.
"""
import os
import socket

import sqlalchemy
import sqlalchemy.engine
from sqlalchemy.engine import URL

OLD, NEW = 55437, int(os.environ.get("PGPORT_NEW", "55900"))


def _fix(url):
    if isinstance(url, str):
        return url.replace(f":{OLD}/", f":{NEW}/")
    if isinstance(url, URL) and url.port == OLD:
        return url.set(port=NEW)
    return url


_orig = sqlalchemy.create_engine


def create_engine(url, *a, **k):
    return _orig(_fix(url), *a, **k)


sqlalchemy.create_engine = create_engine
sqlalchemy.engine.create_engine = create_engine
try:
    import sqlalchemy.ext.asyncio as _aio

    _orig_async = _aio.create_async_engine
    _aio.create_async_engine = lambda url, *a, **k: _orig_async(_fix(url), *a, **k)
except Exception:
    pass

_cc = socket.create_connection


def create_connection(address, *a, **k):
    host, port = address
    return _cc((host, NEW if port == OLD else port), *a, **k)


socket.create_connection = create_connection
