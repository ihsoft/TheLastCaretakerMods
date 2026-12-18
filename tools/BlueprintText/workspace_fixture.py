"""Cleanup of temporary BPT test projects."""
import time


def cleanup_workspace(temp):
    # Windows may briefly report a directory nonempty while its deleted
    # children are still closing. Retry only that transient cleanup error;
    # never suppress test failures or persistent filesystem errors.
    for attempt in range(4):
        try:
            temp.cleanup()
            return
        except OSError as exc:
            if getattr(exc, 'winerror', None) != 145 or attempt == 3:
                raise
            time.sleep(0.1)
