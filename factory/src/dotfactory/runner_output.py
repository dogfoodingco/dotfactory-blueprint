"""Bounded, fair pipe reads for a supervised child."""
import os


def available_chunks(selector, timeout):
    # Cap work per owner tick so a busy child cannot monopolize the coordinator.
    for _ in range(16):
        ready = selector.select(timeout)
        if not ready:
            return
        for key, _mask in ready:
            data = os.read(key.fd, 65536)
            if not data:
                selector.unregister(key.fileobj)
            yield key.data, data
        timeout = 0
