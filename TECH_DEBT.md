# Technical Debt Register

Technical debt is the future cost of a shortcut taken today. Each entry records one shortcut with the five pieces of information from session 11: the **shortcut**, **where** it is, **why** we took it, the **interest** we pay while it stays, and the **fix**, estimated in story points.

Anyone who takes a new shortcut adds an entry in the same pull request (see the review questions in [CONTRIBUTING.md](CONTRIBUTING.md)). When an entry is paid, its status changes to **Paid** with the pull request that fixed it. Entries are never deleted, so at the end of the course we can compare what we owed with what we paid.

Type follows Martin Fowler's quadrants (2009): **deliberate** or **inadvertent**, and **prudent** or **reckless**.

---

## Summary

| ID | Shortcut | Type | Fix (points) | Status |
|----|----------|------|--------------|--------|
| TD-01 | Two meanings for a deleted key | Inadvertent, prudent | 1 | Open (#29) |
| TD-02 | No type hints | Deliberate, prudent | 2 | Open (#28) |
| TD-03 | The index is rebuilt by reading the whole log at startup | Deliberate, prudent | 5 | Open |
| TD-04 | Every write opens and closes the file | Deliberate, prudent | 3 | Open |
| TD-05 | Text format `key,value` with forbidden characters | Deliberate, prudent | 8 | Open |
| TD-06 | A write cut in the middle of a character stops the database from opening | Deliberate, prudent | 5 | Open |

Total open: **24 points**.

---

## Entries

### TD-01 — Two meanings for a deleted key

| | |
|---|---|
| **Shortcut** | A deleted key is written in the log as the string `TOMBSTONE = "__DELETED__"`, but `Log.records()` returns it as `None`, and `Database.build_index()` checks `value is None`. The same idea has two representations in two files. |
| **Where** | `pykv/log.py` (`TOMBSTONE`, `records()`) and `pykv/database.py` (`build_index()`). |
| **Why** | In E1 we hid the log behind the `Log` class and translated the marker to `None` there, without removing the string from the rest of the code. |
| **Interest** | Segments and merge (US-08, US-09, US-10) have to decide again in every new function whether a deleted key is `"__DELETED__"` or `None`. A mistake there makes a deleted key come back after a merge. |
| **Fix** | One single representation, defined in one place, used by every module. **1 point.** Reported by the teacher in #29. |

### TD-02 — No type hints

| | |
|---|---|
| **Shortcut** | The functions of `Database` and `Log` have no type hints. |
| **Where** | `pykv/database.py` and `pykv/log.py`. |
| **Why** | E1 was small, and the docstrings explained the types. |
| **Interest** | Phase 2 adds segments, offsets and file names. Without types it is easy to pass an offset where a path is expected, and the error only shows when a test runs that line. |
| **Fix** | Add type hints to every public function and check them in the CI. **2 points.** Reported by the teacher in #28. |

### TD-03 — The index is rebuilt by reading the whole log at startup

| | |
|---|---|
| **Shortcut** | Every time the database opens, `build_index()` reads the log from the first line to the last. |
| **Where** | `pykv/database.py`, `build_index()`, and `pykv/log.py`, `records()`. |
| **Why** | It is the simplest way to recover after a crash, and it was enough for E1: one million records open in 0.43 s (section 11 of [BACKLOG.md](BACKLOG.md)). |
| **Interest** | Opening time grows with the size of the log, and with segments it grows with every closed segment. |
| **Fix** | Save the index (a "hint" file per segment, as in Bitcask) when a segment is closed, and read only that file at startup. **5 points.** |

### TD-04 — Every write opens and closes the file

| | |
|---|---|
| **Shortcut** | `Log._append_line()` opens the file, writes one line and closes it, on every `set` and every `delete`. |
| **Where** | `pykv/log.py`, `_append_line()`. |
| **Why** | Closing the file after each write is the simplest way to be sure the line is on disk if the program stops. |
| **Interest** | Writes are slow: in the session 8 experiment, one million writes to a single key took about 400 s. |
| **Fix** | Keep the active segment open, write with a buffer and call `flush()` and `os.fsync()` at controlled points. **3 points.** |

### TD-05 — Text format `key,value` with forbidden characters

| | |
|---|---|
| **Shortcut** | Each record is a text line `key,value`. That is why keys cannot contain commas or line breaks, values cannot contain line breaks and `__DELETED__` cannot be a value. |
| **Where** | `pykv/log.py` (format) and `pykv/database.py` (`_check_key()`, `_check_value()`). |
| **Why** | A text file can be read and audited with any editor, which fits the "auditable" promise of US-05. |
| **Interest** | Every client who needs commas in keys or line breaks in values is told "no" (#22). Every new module has to respect the same rules. |
| **Fix** | A binary format with the length of the key and the value in front of each record. It breaks the files that already exist, so it would be a major version (`feat!:`). **8 points.** |

### TD-06 — A write cut in the middle of a character stops the database from opening

| | |
|---|---|
| **Shortcut** | If the program stops in the middle of writing a UTF-8 character, the last line of the log is cut and `records()` raises `UnicodeDecodeError` when the database opens. |
| **Where** | `pykv/log.py`, `records()`. |
| **Why** | Protecting against interrupted writes is US-04, which is Won't in E1 and in E2 (section 9 of [BACKLOG.md](BACKLOG.md)). |
| **Interest** | A power cut at the wrong moment leaves a database that cannot be opened without editing the file by hand. |
| **Fix** | A checksum per record, and ignoring a damaged last line when opening. **5 points.** |
