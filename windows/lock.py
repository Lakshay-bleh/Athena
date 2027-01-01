"""fcntl.flock for Windows: one byte of the file is locked, far behind its end, so that the file can
still be read."""

import msvcrt
import os
import time

LOCK_SH, LOCK_EX, LOCK_NB, LOCK_UN = 1, 2, 4, 8
FAR = 1 << 30


def flock(f, how):
    n = f if isinstance(f, int) else f.fileno()
    at = os.lseek(n, 0, os.SEEK_CUR)
    try:
        while True:
            os.lseek(n, FAR, os.SEEK_SET)
            try:
                return msvcrt.locking(n, msvcrt.LK_UNLCK if how & LOCK_UN else msvcrt.LK_NBLCK, 1)
            except OSError:
                if how & LOCK_UN:
                    return
                if how & LOCK_NB:
                    raise BlockingIOError("somebody else has it") from None
            time.sleep(0.05)
    finally:
        os.lseek(n, at, os.SEEK_SET)
