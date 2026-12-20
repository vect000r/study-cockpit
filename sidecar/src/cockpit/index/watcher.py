import contextlib
import threading
import time
from collections.abc import Callable
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

IGNORED_DIRECTORIES = {".cockpit", ".obsidian"}
TEMP_SUFFIXES = (".tmp",)
TEMP_PREFIXES = (".~",)


def is_ignored(path: Path, vault: Path) -> bool:
    try:
        parts = path.relative_to(vault).parts
    except ValueError:
        return True
    name = path.name
    return (
        bool(IGNORED_DIRECTORIES.intersection(parts))
        or name.endswith(TEMP_SUFFIXES)
        or name.startswith(TEMP_PREFIXES)
    )


class Debouncer:
    def __init__(
        self,
        deliver: Callable[[set[Path]], None],
        delay: float,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.deliver = deliver
        self.delay = delay
        self.clock = clock
        self.pending: set[Path] = set()
        self.last = 0.0
        self.lock = threading.Lock()

    def add(self, *paths: Path) -> None:
        with self.lock:
            self.pending.update(paths)
            self.last = self.clock()

    def flush_due(self) -> bool:
        with self.lock:
            if not self.pending or self.clock() - self.last < self.delay:
                return False
            batch, self.pending = self.pending, set()
        try:
            self.deliver(batch)
        except Exception:
            with self.lock:
                self.pending |= batch
                self.last = self.clock()
            raise
        return True


class VaultWatcher(FileSystemEventHandler):
    def __init__(
        self, vault: Path, deliver: Callable[[set[Path]], None], delay: float = 2.0
    ) -> None:
        self.vault = vault
        self.debouncer = Debouncer(deliver, delay)
        self.observer = Observer()
        self.stopped = threading.Event()
        self.thread = threading.Thread(target=self.loop, daemon=True)

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory or event.event_type == "opened":
            return
        paths = [Path(str(event.src_path))]
        destination = getattr(event, "dest_path", "")
        if destination:
            paths.append(Path(str(destination)))
        kept = [path for path in paths if not is_ignored(path, self.vault)]
        if kept:
            self.debouncer.add(*kept)

    def loop(self) -> None:
        while not self.stopped.wait(min(self.debouncer.delay / 4, 0.25)):
            with contextlib.suppress(Exception):
                self.debouncer.flush_due()

    def start(self) -> None:
        self.observer.schedule(self, str(self.vault), recursive=True)
        self.observer.start()
        self.thread.start()

    def stop(self) -> None:
        self.stopped.set()
        self.observer.stop()
        self.observer.join(timeout=5)
        self.thread.join(timeout=5)
