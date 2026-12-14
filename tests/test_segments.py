"""Tests for phase 2: the log is split into segments with a maximum size."""

import os

import pytest

from pykv import Database
from pykv.segments import closed_segments, segment_name

# Each record "kN,vN\n" is 6 bytes, so 4 records fill a 24-byte segment
SMALL = 24


@pytest.fixture
def db(tmp_path):
    """A database with tiny segments, so they close after a few writes."""
    return Database(tmp_path / "test_data.txt", max_segment_size=SMALL)


def test_segment_names_keep_their_number_and_range():
    """SR-08.2: closed segments are numbered and merged ones keep their range."""
    assert segment_name(1, 1) == "segment-000001.log"
    assert segment_name(3, 4) == "segment-000003-000004.log"


def test_active_segment_closes_at_the_maximum_size(db):
    """SR-08.1: when the active segment reaches the size, it is closed."""
    # Act: 4 records of 6 bytes fill the 24-byte segment
    for i in range(4):
        db.set(f"k{i}", f"v{i}")

    # Assert: one closed segment with the 4 records and an empty active one
    segments = closed_segments(db.path)
    assert [(first, last) for first, last, _ in segments] == [(1, 1)]
    assert os.path.getsize(segments[0][2]) == 24
    assert os.path.getsize(db.path) == 0


def test_writes_continue_in_a_new_active_segment(db):
    """SR-08.1: after closing, new writes go to the active segment."""
    # Arrange
    for i in range(4):
        db.set(f"k{i}", f"v{i}")

    # Act
    db.set("k9", "v9")

    # Assert
    with open(db.path, "rb") as f:
        assert f.read() == b"k9,v9\n"


def test_get_reads_closed_segments(db):
    """SR-08.3: get finds keys whose last record is in a closed segment."""
    # Arrange: 9 records, so some segments are closed
    for i in range(9):
        db.set(f"k{i}", f"v{i}")

    # Act and Assert
    assert closed_segments(db.path)
    assert [db.get(f"k{i}") for i in range(9)] == [f"v{i}" for i in range(9)]


def test_restart_rebuilds_the_index_in_order(db):
    """SR-08.4: on restart the newest record of each key wins."""
    # Arrange: the same key written in three different segments
    db.set("city", "Paris")
    for i in range(3):
        db.set(f"k{i}", f"v{i}")
    db.set("city", "Rome")
    for i in range(3, 6):
        db.set(f"k{i}", f"v{i}")
    db.set("city", "Oslo")

    # Act
    reopened = Database(db.path, max_segment_size=SMALL)

    # Assert
    assert reopened.get("city") == "Oslo"
    assert reopened.get("k5") == "v5"


def test_tombstone_in_a_newer_segment_survives_restart(db):
    """SR-08.4: a delete in a newer segment hides the value of an older one."""
    # Arrange
    db.set("city", "Paris")
    for i in range(3):
        db.set(f"k{i}", f"v{i}")  # The segment with "city" is closed

    # Act
    db.delete("city")
    reopened = Database(db.path, max_segment_size=SMALL)

    # Assert
    assert reopened.get("city") is None
