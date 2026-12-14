"""Opt-in stage timings; no credentials or remote response payloads."""
import os
import time
import sys
from contextlib import contextmanager

@contextmanager
def timed(label):
    start=time.monotonic()
    try:
        yield
    finally:
        if os.environ.get('AMS_TIMING','false').lower()=='true':
            print(f'TIMING {label}: {time.monotonic()-start:.2f}s',file=sys.stderr,flush=True)
