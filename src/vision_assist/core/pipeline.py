"""Frame processing that is independent of the CLI."""

import os
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor

from vision_assist.frames import Frame


def map_frames(transform: Callable[[Frame], Frame], frames: Iterable[Frame]) -> Iterator[Frame]:
    """Apply `transform` in parallel threads. Keeps the order and holds only a few frames."""
    workers = os.cpu_count() or 1
    pending: deque[Future[Frame]] = deque()
    with ThreadPoolExecutor(workers) as pool:
        for frame in frames:
            pending.append(pool.submit(transform, frame))
            if len(pending) > workers:
                yield pending.popleft().result()
        while pending:
            yield pending.popleft().result()
