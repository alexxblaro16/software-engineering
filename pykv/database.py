import os
import tempfile
from pathlib import Path

from pykv.log import TOMBSTONE, Log
from pykv.segments import (
    Segment,
    clean_up,
    closed_segments,
    generation,
    segment_folder,
    segment_name,
)

MAX_SEGMENT_SIZE: int = 1024 * 1024  # 1 MiB


class Database:
    """Key-value database stored in an append-only log file."""

    def __init__(
        self,
        path: str | Path = "db.txt",
        max_segment_size: int = MAX_SEGMENT_SIZE,
    ) -> None:
        self.path: str = str(path)  # Active segment
        self.max_segment_size: int = max_segment_size
        self.log: Log = Log(self.path)
        # Hash map / Index in memory: stores { "key": byte_offset }
        self.index: dict[str, int] = {}
        # { "key": segment file of its latest record }
        self.segment_of: dict[str, str] = {}
        self.build_index()

    def _check_key(self, key: str) -> None:
        """Raises a clear error if the key cannot be stored in the log."""
        if not isinstance(key, str):
            raise TypeError("The key must be a string")
        if key == "":
            raise ValueError("The key cannot be empty")
        if "," in key or "\n" in key or "\r" in key:
            raise ValueError("The key cannot contain commas or line breaks")

    def _check_value(self, value: str) -> None:
        """Raises a clear error if the value cannot be stored in the log."""
        if not isinstance(value, str):
            raise TypeError("The value must be a string")
        if "\n" in value or "\r" in value:
            raise ValueError("The value cannot contain line breaks")
        if value == TOMBSTONE:
            raise ValueError(f"{TOMBSTONE} is reserved to mark deleted keys")

    def build_index(self) -> None:
        """Reads the segments from oldest to newest, the active one last."""
        clean_up(self.path)
        self.index.clear()
        self.segment_of.clear()
        files = [path for _, _, path in closed_segments(self.path)]
        for file in files + [self.path]:
            for offset, key, value in Log(file).records():
                if value == TOMBSTONE:
                    self.index.pop(key, None)  # Tombstone: remove from index
                    self.segment_of.pop(key, None)
                else:
                    self.index[key] = offset
                    self.segment_of[key] = file

    def _close_active_segment_if_full(self) -> None:
        if os.path.getsize(self.path) < self.max_segment_size:
            return
        segments = closed_segments(self.path)
        number = segments[-1][1] + 1 if segments else 1
        os.makedirs(segment_folder(self.path), exist_ok=True)
        closed = os.path.join(segment_folder(self.path), segment_name(number, number))
        os.replace(self.path, closed)
        open(self.path, "w", encoding="utf-8").close()
        for key, file in self.segment_of.items():
            if file == self.path:
                self.segment_of[key] = closed
        self._merge_while_needed()

    def _merge_while_needed(self) -> None:
        """Generation rule: merge the two newest closed segments while they
        have the same generation."""
        while True:
            segments = closed_segments(self.path)
            if len(segments) < 2:
                return
            older, newer = segments[-2], segments[-1]
            if generation(*older[:2]) != generation(*newer[:2]):
                return
            includes_oldest = older == segments[0]
            self._merge(older, newer, includes_oldest)

    def _merge(self, older: Segment, newer: Segment, includes_oldest: bool) -> None:
        """Writes the last record of each key of both segments to one file."""
        latest: dict[str, str] = {}
        for file in (older[2], newer[2]):
            for _, key, value in Log(file).records():
                latest.pop(key, None)  # Keep the order of the last write
                latest[key] = value

        folder = segment_folder(self.path)
        merged = os.path.join(folder, segment_name(older[0], newer[1]))
        handle, temporary = tempfile.mkstemp(dir=folder, suffix=".tmp")
        offsets: dict[str, int] = {}
        with os.fdopen(handle, "wb") as f:
            for key, value in latest.items():
                if value == TOMBSTONE and includes_oldest:
                    continue  # No older segment can hold this key
                offsets[key] = f.tell()
                f.write(f"{key},{value}\n".encode())
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, merged)

        for key, offset in offsets.items():
            if self.segment_of.get(key) in (older[2], newer[2]):
                self.index[key] = offset
                self.segment_of[key] = merged
        os.remove(older[2])
        os.remove(newer[2])

    def set(self, key: str, value: str) -> bool:
        """Appends data to the log and updates the hash map.

        Returns True once the record is written. Invalid input raises an
        error before anything is written.
        """
        self._check_key(key)
        self._check_value(value)
        self.index[key] = self.log.append(key, value)
        self.segment_of[key] = self.path
        self._close_active_segment_if_full()
        return True

    def get(self, key: str) -> str | None:
        """Retrieves data using the hash map (no full file scan)."""
        self._check_key(key)
        if key not in self.index:
            return None
        return Log(self.segment_of[key]).read(self.index[key])

    def delete(self, key: str) -> bool:
        """Deletes by writing a tombstone and removing it from the hash map.

        Returns True if the key existed and was deleted, and False if there
        was nothing to delete (in that case nothing is written to the log).
        """
        self._check_key(key)
        if key not in self.index:
            return False
        self.log.append_tombstone(key)
        del self.index[key]
        del self.segment_of[key]
        self._close_active_segment_if_full()
        return True
