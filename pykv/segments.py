import os
from pathlib import Path

PREFIX: str = "segment-"
SUFFIX: str = ".log"

Segment = tuple[int, int, str]


def segment_folder(path: str | Path) -> str:
    """Folder where the closed segments of a database live."""
    return f"{path}.segments"


def segment_name(first: int, last: int) -> str:
    """segment-000001.log, or segment-000001-000002.log for a merged range."""
    if first == last:
        return f"{PREFIX}{first:06d}{SUFFIX}"
    return f"{PREFIX}{first:06d}-{last:06d}{SUFFIX}"


def parse_name(name: str) -> tuple[int, int] | None:
    """Returns (first, last) for a segment file name, or None if it is not one."""
    if not (name.startswith(PREFIX) and name.endswith(SUFFIX)):
        return None
    numbers = name[len(PREFIX) : -len(SUFFIX)].split("-")
    if len(numbers) not in (1, 2) or not all(n.isdigit() for n in numbers):
        return None
    first, last = int(numbers[0]), int(numbers[-1])
    return first, last


def closed_segments(path: str | Path) -> list[Segment]:
    """Closed segments as (first, last, full_path), oldest first."""
    folder = segment_folder(path)
    if not os.path.isdir(folder):
        return []
    found: list[Segment] = []
    for name in os.listdir(folder):
        numbers = parse_name(name)
        if numbers:
            found.append((numbers[0], numbers[1], os.path.join(folder, name)))
    return sorted(found)


def generation(first: int, last: int) -> int:
    """How many times the data of a segment has been merged (1-2 -> 1, 1-4 -> 2)."""
    return (last - first + 1).bit_length() - 1


def clean_up(path: str | Path) -> None:
    """Deletes what an interrupted merge left behind.

    A temporary file is an unfinished merge. A segment whose range is inside
    another one was already merged, but could not be deleted.
    """
    folder = segment_folder(path)
    if not os.path.isdir(folder):
        return
    for name in os.listdir(folder):
        if name.endswith(".tmp"):
            os.remove(os.path.join(folder, name))
    segments = closed_segments(path)
    for first, last, file in segments:
        for other_first, other_last, other in segments:
            covered = other_first <= first and last <= other_last
            if other != file and covered:
                os.remove(file)
                break
