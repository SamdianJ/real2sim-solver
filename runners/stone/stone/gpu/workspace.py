"""Private, non-aliasing storage for short-lived arrays during graph capture."""

import threading
from contextlib import contextmanager

import warp as wp

_CAPTURE_LOCK = threading.RLock()


class Scratch:
    """Keep each temporary alive and at a stable address for graph replay.

    ScopedAllocator affects the device at capture time, so unrelated threads
    must still use the original allocator. Only a single stream may replay an
    individual Stepper, just as for its mutable MJWarp Data.
    """

    def __init__(self, device, worlds, graphs=2):
        self.device = device
        # Per graph the C10 MJWarp context uses ~5 MiB per world including
        # convex collision and sparse Newton scratch. Keep graph ranges disjoint.
        self.storage = wp.empty(
            (2 + graphs * 6 * worlds) * 2**20, dtype=wp.uint8, device=device
        )
        self.offset = 0
        self.owner = threading.get_ident()

    def allocate(self, size_in_bytes):
        if threading.get_ident() != self.owner:
            return self.parent.allocate(size_in_bytes)
        start = self.offset
        self.offset += ((size_in_bytes + 255) // 256) * 256
        if self.offset > self.storage.size:
            raise MemoryError("Stone CUDA graph workspace exhausted")
        return self.storage.ptr + start

    def deallocate(self, ptr, size_in_bytes):
        if not self.storage.ptr <= ptr < self.storage.ptr + self.storage.size:
            self.parent.deallocate(ptr, size_in_bytes)

    @contextmanager
    def scope(self):
        with _CAPTURE_LOCK:
            self.parent = wp.get_device_allocator(self.device)
            with wp.ScopedAllocator(self.device, self):
                yield
