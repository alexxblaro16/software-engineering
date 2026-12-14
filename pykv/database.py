import os

from pykv.log import TOMBSTONE, Log
from pykv.segments import closed_segments, segment_folder, segment_name

MAX_SEGMENT_SIZE = 1024 * 1024  # 1 MiB


class Database:
    """Key-value database stored in an append-only log file."""

    def __init__(self, path="db.txt", max_segment_size=MAX_SEGMENT_SIZE):
        self.path = str(path)  # Active segment
        self.max_segment_size = max_segment_size
        self.log = Log(self.path)
        # Hash map / Index in memory: stores { "key": byte_offset }
        self.index = {}
        # { "key": segment file of its latest record }
        self.segment_of = {}
        self.build_index()

    def _check_key(self, key):
        """Raises a clear error if the key cannot be stored in the log."""
        if not isinstance(key, str):
            raise TypeError("The key must be a string")
        if key == "":
            raise ValueError("The key cannot be empty")
        if "," in key or "\n" in key or "\r" in key:
            raise ValueError("The key cannot contain commas or line breaks")

    def _check_value(self, value):
        """Raises a clear error if the value cannot be stored in the log."""
        if not isinstance(value, str):
            raise TypeError("The value must be a string")
        if "\n" in value or "\r" in value:
            raise ValueError("The value cannot contain line breaks")
        if value == TOMBSTONE:
            raise ValueError(f"{TOMBSTONE} is reserved to mark deleted keys")

    def build_index(self):
        """Reads the segments from oldest to newest, the active one last."""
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

    def _close_active_segment_if_full(self):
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

    def set(self, key, value):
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

    def get(self, key):
        """Retrieves data using the hash map (no full file scan)."""
        self._check_key(key)
        if key not in self.index:
            return None
        return Log(self.segment_of[key]).read(self.index[key])

    def delete(self, key):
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
