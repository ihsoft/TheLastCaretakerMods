"""Process-scoped file locks. Keep the stream open for the whole critical section."""

from contextlib import contextmanager
import os
from pathlib import Path
import time


def try_lock(path):
    stream = Path(path).open('a+b')
    try:
        if stream.seek(0, 2) == 0:
            stream.write(b' ')
            stream.flush()
        stream.seek(0)
    except BaseException:
        stream.close()
        raise
    try:
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return stream
    except (BlockingIOError, PermissionError):
        stream.close()
        return None
    except BaseException:
        stream.close()
        raise


@contextmanager
def mutex(path):
    stream = None
    try:
        while stream is None:
            stream = try_lock(path)
            if stream is None:
                time.sleep(.1)
        yield
    finally:
        if stream:
            stream.close()
