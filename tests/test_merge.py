"""Tests for phase 2: closed segments are merged with the generation rule."""

import os

import pytest

from pykv import Database
from pykv.segments import closed_segments, generation, segment_folder

SMALL = 24  # 4 records of 6 bytes ("kN,vN\n") close a segment


@pytest.fixture
def db(tmp_path):
    return Database(tmp_path / "test_data.txt", max_segment_size=SMALL)


def ranges(db):
    return [(first, last) for first, last, _ in closed_segments(db.path)]


def close_segments(db, count, prefix="k"):
    """Writes new keys until `count` more segments have been closed."""
    i = 0
    for _ in range(count):
        while True:
            db.set(f"{prefix}{i}", "v")
            i += 1
            if os.path.getsize(db.path) == 0:
                break


def test_generation_comes_from_the_range():
    """SR-09.2: a range of 2^g segments has generation g."""
    assert generation(1, 1) == 0
    assert generation(1, 2) == 1
    assert generation(1, 4) == 2


@pytest.mark.parametrize(
    "closed, expected",
    [
        (1, [(1, 1)]),
        (2, [(1, 2)]),
        (3, [(1, 2), (3, 3)]),
        (4, [(1, 4)]),
        (6, [(1, 4), (5, 6)]),
    ],
)
def test_generation_rule(db, closed, expected):
    """SR-09.1: the two newest closed segments merge if they share generation."""
    # Act
    close_segments(db, closed)

    # Assert
    assert ranges(db) == expected


def test_merge_keeps_the_last_value_of_each_key(db):
    """SR-09.3: the merged segment keeps only the newest record of each key."""
    # Arrange
    db.set("city", "Paris")
    close_segments(db, 1, prefix="a")  # 3 more records close segment 1
    db.set("city", "Rome")

    # Act: close segment 2, so 1 and 2 merge
    close_segments(db, 1, prefix="b")

    # Assert
    assert ranges(db) == [(1, 2)]
    merged = closed_segments(db.path)[0][2]
    with open(merged, "rb") as f:
        assert f.read().count(b"city,") == 1
    assert db.get("city") == "Rome"
    assert Database(db.path, max_segment_size=SMALL).get("city") == "Rome"


def test_tombstone_survives_merge_and_restart(db):
    """SR-09.4 regression: delete, merge, restart, and the key does not exist."""
    # Arrange: "city" is written in segment 1 and deleted in segment 2
    db.set("city", "Paris")
    close_segments(db, 1, prefix="a")
    db.delete("city")

    # Act: segments 1 and 2 merge, then the database is reopened
    close_segments(db, 1, prefix="b")
    reopened = Database(db.path, max_segment_size=SMALL)

    # Assert
    assert ranges(reopened) == [(1, 2)]
    assert reopened.get("city") is None


def test_merge_without_the_oldest_segment_keeps_the_tombstone(db):
    """SR-09.4: merging 5 and 6 keeps the tombstone, because 1-4 holds the value."""
    # Arrange: "city" lives in segments 1-4 and is deleted in segment 5
    db.set("city", "Paris")
    close_segments(db, 4, prefix="a")
    db.delete("city")

    # Act: segments 5 and 6 are merged without 1-4
    close_segments(db, 2, prefix="c")
    reopened = Database(db.path, max_segment_size=SMALL)

    # Assert
    assert ranges(reopened) == [(1, 4), (5, 6)]
    with open(closed_segments(db.path)[1][2], "rb") as f:
        assert b"city,__DELETED__\n" in f.read()
    assert reopened.get("city") is None


def test_restart_cleans_up_an_interrupted_merge(db):
    """SR-09.5: temporary files and already merged segments are deleted on startup."""
    # Arrange: simulate a crash after os.replace but before removing the inputs
    close_segments(db, 2)
    folder = segment_folder(db.path)
    for name in ("segment-000001.log", "segment-000002.log"):
        with open(os.path.join(folder, name), "wb") as f:
            f.write(b"k0,old\n")
    with open(os.path.join(folder, "half.tmp"), "wb") as f:
        f.write(b"k1,half")

    # Act
    reopened = Database(db.path, max_segment_size=SMALL)

    # Assert
    assert sorted(os.listdir(folder)) == ["segment-000001-000002.log"]
    assert reopened.get("k0") == "v"
