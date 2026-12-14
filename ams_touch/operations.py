"""Cross-process GUI exclusion on a shared local /data mount."""
import fcntl
from contextlib import contextmanager
from pathlib import Path

class OperationBusy(RuntimeError):
    pass

@contextmanager
def operation_lock(data_dir='/data'):
    path=Path(data_dir)/'operation.lock'
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a') as handle:
        try:
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise OperationBusy('Another AMS-Touch GUI operation is running') from exc
        try:
            yield
        finally:
            fcntl.flock(handle,fcntl.LOCK_UN)
