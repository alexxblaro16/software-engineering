# PyKV: Python Key-Value Database Engine

An ultralightweight key-value database engine written in pure Python, built for programmers who need a simple, reliable and auditable way to read, write and modify data.

PyKV is developed as the Software Engineering course project at **UDIT**.

---

## Description

PyKV stores data using three simple ideas:

- **Append-only log:** every operation (`set` and `delete`) is appended to the end of a single data file. Existing records are never overwritten, so the file is a complete, ordered history of everything that happened to the data.
- **In-memory hash index:** a hash map (a Python `dict`) keeps, for every key, the byte position of its most recent record in the log file.
- **`f.seek()` byte jumps:** to read a value, the engine looks up the key in the hash index and jumps directly to the stored byte offset with `f.seek()`. It never scans the whole file, so read time does not grow with the size of the log.

Deletions are recorded as **tombstones**: special records appended to the log that mark a key as removed while keeping the previous history intact. When the database is opened, the index is rebuilt by reading the log from start to end, so the latest record of each key (or its tombstone) determines its current state.

```
   set("a", 1)   set("b", 2)   set("a", 3)   delete("b")
        │             │             │             │
        ▼             ▼             ▼             ▼
  ┌───────────┬───────────┬───────────┬───────────┐
  │  a = 1    │  b = 2    │  a = 3    │ b (tomb.) │   append-only log
  └───────────┴───────────┴───────────┴───────────┘
        Hash index (in memory):   a → offset of "a = 3"
                                  b → removed
```

---

## Authors / Team

| Name |
|------|
| Alejandro Blanco Rodríguez |
| Gabriel Calvo Ballesteros |
| Jorge Tort Soler |

Software Engineering course, UDIT.

---

## Key Features

- **Simple key-value operations:** `set`, `get` and `delete`, designed for a fast and intuitive workflow for Python developers.
- **Optimized performance:** operations are designed to respond in **under 500 ms**, thanks to the in-memory hash index and direct access to data with `f.seek()`, even with large amounts of data.
- **Constant auditing through the log:** the append-only log keeps the full history of insertions, modifications and deletions (via tombstones), so the workflow can always be traced and reviewed.
- **Crash recovery:** the index is rebuilt from the log every time the database is opened, without manual intervention.
- **Robust text encoding:** data is stored using explicit UTF-8 encoding so that international text (for example, Cyrillic) is saved and retrieved correctly on any operating system.
- **Portable and lightweight:** pure Python with no runtime dependencies, designed to run on multiple operating systems and on older machines.

---

## Prerequisites & Environment Setup

### Prerequisites

- [Python 3.12](https://www.python.org/downloads/) or newer (the CI runs on 3.12)
- [Git](https://git-scm.com/downloads)

### 1. Clone the repository

```bash
git clone https://github.com/alexxblaro16/software-engineering.git
cd software-engineering
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

On some systems the command is `python3` instead of `python`.

### 3. Activate the virtual environment

**Windows (PowerShell):**

```powershell
venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**

```cmd
venv\Scripts\activate.bat
```

**Linux / macOS:**

```bash
source venv/bin/activate
```

When the environment is active, your terminal prompt shows `(venv)` at the beginning.

### 4. Install dependencies

The project uses the following development tools:

| Tool | Purpose |
|------|---------|
| `pytest` | Automated testing |
| `pytest-cov` | Test coverage of the `pykv` module |
| `ruff` | Linting, import order and code formatting |

Install them with:

```bash
pip install -r requirements.txt
```

To leave the virtual environment, run `deactivate`.

---

## Usage Example

```python
from pykv import Database

db = Database("data.log")

db.set("greeting", "Hello")  # True: the record was written
print(db.get("greeting"))  # Hello

db.set("greeting", "Привет")  # modification: a new record is appended
print(db.get("greeting"))  # Привет

db.delete("greeting")  # True: a tombstone is appended to the log
print(db.get("greeting"))  # None (key no longer available)
db.delete("greeting")  # False: there was nothing to delete
```

### What each operation returns

| Operation | Returns | Writes to the log |
|-----------|---------|-------------------|
| `set(key, value)` | `True` once the record is written | One line, `key,value` |
| `get(key)` | The latest value, or `None` if the key does not exist | Nothing |
| `delete(key)` | `True` if the key existed, `False` if there was nothing to delete | A tombstone, only when it returns `True` |

Invalid keys or values raise a `TypeError` or a `ValueError` before anything is written.

### Rules for keys and values

- Keys must be non-empty strings with no commas and no line breaks. If not, `set`, `get` and `delete` raise a `TypeError` or a `ValueError` with a clear message, and nothing is written to the log.

- Values must be strings with no line breaks. `__DELETED__` cannot be used as a value, because the log uses it to mark deleted keys (tombstones).

- Values can contain commas. Each line of the log is `key,value`, and only the first comma separates the key from the value. That is why commas are forbidden in keys and allowed in values.

- `get` on a key that does not exist returns `None`, like `dict.get`, instead of raising `KeyError`.

The full list of rules, written as system requirements, is in section 9 of [BACKLOG.md](BACKLOG.md).

### Data file and history

The log is a plain UTF-8 text file that only grows: every `set` and every `delete` adds a line, even for a key that already exists. Opening the database reads the whole file to rebuild the index. In our experiment, 1,000,000 writes to a single key produced a 21.9 MB file that takes 0.43 s to open (section 11 of [BACKLOG.md](BACKLOG.md)). To repeat it:

```bash
python experiments/log_growth.py
```

### Segments

The log is split into segments. The file you pass to `Database` is the
active segment, and every write goes there. When it reaches
**1 MiB (1,048,576 bytes)** it is closed: it moves to the folder
`<file>.segments` as `segment-000001.log`, `segment-000002.log`... and a
new empty active segment is created. Closed segments never change.

The size can be changed with `Database("data.log", max_segment_size=...)`.
This is system requirement SR-08.1 in section 12 of [BACKLOG.md](BACKLOG.md).

### Merge

Closed segments are merged automatically with the **generation rule**:
after a segment is closed, while the two newest closed segments have
the same generation, they are merged into one. A merged segment is
named after the range it replaces (`segment-000001-000004.log`), and
its generation is log2 of the number of segments in the range.

- The merged segment keeps only the newest record of each key.
- A tombstone is only dropped if the merge includes the oldest segment.
- The merge writes a temporary file, syncs it to disk and renames it
  with `os.replace`; only then are the old segments deleted. On startup,
  temporary files and segments covered by a range are deleted.

This means the old versions of a key in closed segments are deleted
(see section 12.7 of [BACKLOG.md](BACKLOG.md)). These are system
requirements SR-09.1 to SR-09.5.

---

## Running Tests

With the virtual environment active, run the whole test suite from the root of the repository:

```bash
pytest
```

For more detailed output:

```bash
pytest -v
```

To run a single test file:

```bash
pytest tests/test_db.py
```

If everything is working correctly, pytest finishes with all tests marked as passed (green). Any failure is reported with the test name and the line where it occurred.

### Coverage

The CI measures how much of the `pykv` module the tests run, counting both lines and branches. It fails if the coverage drops below 90%. To see it locally, with the lines that no test reaches:

```bash
pytest --cov --cov-report=term-missing
```

### Code quality checks

```bash
ruff check .           # style, import order and common bugs
ruff check --fix .     # fix what ruff can fix by itself
ruff format .          # format the code
```

The rules for ruff and coverage are in `pyproject.toml`. The CI runs `ruff check .` and `ruff format --check .`, so run both before pushing.

---

## Repository Structure

```
.
├── pykv/            # PyKV module
│   ├── __init__.py
│   ├── database.py  # Database class: in-memory hash index and set/get/delete
│   └── log.py       # Log class: everything about the append-only log file
├── tests/           # Automated tests (pytest)
│   ├── test_db.py
│   ├── test_validation.py
│   └── test_system_requirements.py
├── experiments/     # Measurements that are not tests
│   └── log_growth.py  # How much the log grows with a single key
├── BACKLOG.md       # Product backlog: stories, system requirements, E1 closing and experiment
├── CONTRIBUTING.md  # Branching strategy, commit and pull request rules, releases
├── TECH_DEBT.md     # Technical debt register
├── requirements.txt # Development dependencies (pytest, pytest-cov, ruff)
├── pyproject.toml   # Configuration for ruff and coverage
├── .github/         # Workflows (tests and release-please) and CODEOWNERS
├── .gitignore       # Files ignored by Git (e.g. venv/, __pycache__/, data files)
└── README.md        # Project documentation (this file)
```


---

## How We Work

We use **Scrum** with practices from **Extreme Programming**.

- **Scrum:** we work in sprints that end with a delivery to the client (E1 with `v1.0`, E2 with `v2.0`). We have a Product Owner, a Scrum Master and developers, and roles rotate in every delivery. We estimate with Planning Poker, measure our velocity and close each sprint with a review and a retrospective (section 12 of [BACKLOG.md](BACKLOG.md)).
- **Extreme Programming:** tests before the fix (regression tests), continuous integration with GitHub Actions, small pull requests reviewed by another member, and refactoring with the tests green (the `Log` class).

These are our answers to the four questions for choosing a methodology:

| Question | Our answer | What it means for us |
|----------|------------|----------------------|
| Do the requirements change? | Yes. Every session brings new requirements (segments, merge) and our client team opens issues that change the contract (#21, #22). | A short cycle with a review at the end of each sprint, so changes enter the backlog and not the middle of a task. That is why we use Scrum and not a plan made once at the start. |
| How much does a failure cost? | Little money and no lives, but a wrong `get` or a lost key breaks the trust in a database. | We do not need to plan every test in advance as in the V-model, but every fix has a regression test and nothing enters `main` with the CI red. |
| How many teams are there? | One team of three, plus the team that is our client. | We coordinate inside one Scrum team. We do not need Nexus. With our client team we talk through issues and pull requests. |
| Is there an external supervisor? | Yes, the teacher checks each delivery by its tag. | Each requirement is traceable: user story, acceptance criteria, system requirement and the test that checks it (sections 9 and 12 of [BACKLOG.md](BACKLOG.md)). |

---

## Contributing

Nobody pushes directly to `main`. We use **GitHub Flow**: one short branch per issue, named after the commit type (`feat/...`, `fix/...`, `docs/...`), Conventional Commits, a green CI (ruff and pytest with coverage) and a review by another member before merging.

The full rules, the questions the reviewer checks and how to resolve merge conflicts are in [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Releases

Versions follow [Semantic Versioning](https://semver.org/) and are published by **release-please** from the commits in `main` (`fix:` → patch, `feat:` → minor, `feat!:` → major). Each release updates `CHANGELOG.md` and `version.txt` and creates the tag. E1 was delivered as `v1.0`, and E2 is delivered as `v2.0.0`. See section 6 of [CONTRIBUTING.md](CONTRIBUTING.md).

---

## Delivery data (E2)

The data of how each delivery was made, so we can compare what we estimated with what we did:

| Data | Where |
|------|-------|
| Estimated points | 18 points in the Must stories US-08, US-09 and US-10 (sections 12.2 and 12.4 of [BACKLOG.md](BACKLOG.md)). |
| Completed points | 18 points: US-08, US-09 and US-10 are in `main` (PRs #35 and #36). |
| Velocity | E1: 18 points per sprint (section 10 of [BACKLOG.md](BACKLOG.md)). E2: 18 points in one sprint, the same as E1. |
| Roles of the phase | Section 12.8 of [BACKLOG.md](BACKLOG.md). They change in every delivery. |
| Defects | Issues with the labels [`defect` and `phase-2`](https://github.com/alexxblaro16/software-engineering/issues?q=label%3Adefect+label%3Aphase-2). |
| Requirement changes | Issues with the label [`requirement-change`](https://github.com/alexxblaro16/software-engineering/issues?q=label%3Arequirement-change). |
| Technical debt | [TECH_DEBT.md](TECH_DEBT.md). |

---

## Documentation

The product backlog, with the user stories and acceptance criteria that drive the development of the project, is available in [BACKLOG.md](BACKLOG.md). The phase 2 backlog (E2) is in section 12.
