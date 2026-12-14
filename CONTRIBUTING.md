# Contributing to PyKV

This guide explains how the three of us work on the repository: which branching strategy we use, how branches and commits are named, and what a pull request needs before it is merged.

---

## 1. Branching strategy: GitHub Flow

We use **GitHub Flow**:

- There is one long-lived branch, `main`, and it is always green. Everything in `main` has passed the CI and a review.
- Every task gets a short branch from `main`. A branch lives for one or a few days, never weeks.
- A branch goes back to `main` through a pull request that another member reviews.
- Releases are made after merging: release-please reads the commits in `main` and prepares the next version (section 6).

### Why GitHub Flow fits how we work

We use Scrum with practices from Extreme Programming (README, "How We Work"):

| Strategy | Why we did or did not choose it |
|----------|---------------------------------|
| **GitHub Flow** | It matches our sprints: small tasks, one issue per branch, a review in every pull request and `main` ready to be delivered at the end of the sprint. |
| GitFlow | It needs `develop`, release branches and hotfix branches. For a team of three with one delivery per phase, that is more branches to keep in sync than code to protect. |
| Trunk-based development | It needs a very fast test suite and feature toggles to merge unfinished work into `main` every day. We prefer that every change is reviewed before it reaches `main`, as Daniel asks for each pull request. |

---

## 2. Branch names

A branch name starts with the Conventional Commits type of the change, followed by a short description in English with hyphens:

```
<type>/<short-description>
```

| Type | When | Example |
|------|------|---------|
| `feat` | New behaviour for whoever uses PyKV | `feat/segments` |
| `fix` | A defect is corrected | `fix/single-tombstone` |
| `test` | Only tests are added or changed | `test/tombstone-regression` |
| `refactor` | The code changes but the behaviour does not | `refactor/hide-log-format` |
| `docs` | Documentation only | `docs/contributing-release` |
| `ci` | GitHub Actions or tooling | `ci/ruff-coverage` |
| `chore` | Maintenance that changes nothing for the user | `chore/update-dependencies` |

One branch solves one issue. If a branch starts to solve two things, split it.

---

## 3. Commit messages

Commits follow [Conventional Commits](https://www.conventionalcommits.org/): `type: what changes`, in English and in the imperative.

```
feat: split the log into segments with a maximum size
fix: keep a single tombstone marker
test: check that a deleted key does not come back after a merge
```

The type matters, because release-please uses it to decide the next version (section 6):

| Commit | Next version |
|--------|--------------|
| `fix:` | Patch: `2.0.0` → `2.0.1` |
| `feat:` | Minor: `2.0.0` → `2.1.0` |
| `feat!:` or a `BREAKING CHANGE:` footer | Major: `2.0.0` → `3.0.0` |
| `test:`, `docs:`, `ci:`, `chore:`, `refactor:` | No new version |

Use `!` when a change breaks the data that is already stored, for example a new log format that old files cannot be read with.

---

## 4. Pull requests

### Before opening one

Run the same checks as the CI:

```bash
ruff check --fix .
ruff format .
pytest --cov
```

### Rules

1. **Nobody pushes to `main`.** Every change goes through a pull request.
2. **One pull request per issue**, small enough to review in a few minutes. The description says what changes and why, and links the issue with `Closes #N`.
3. **The CI must be green:** `ruff check`, `ruff format --check` and `pytest` with at least 90% coverage.
4. **Another member reviews it.** The author never approves their own pull request.
5. **Merge with "Create a merge commit"** and delete the branch. Release-please needs the full commit messages in `main`.

### What the reviewer checks

The reviewer answers these questions. They are our Definition of Done (section 4 of [BACKLOG.md](BACKLOG.md)). If any answer is "no", the reviewer asks for changes.

1. Does it solve the linked issue, and only that issue?
2. Is the CI green?
3. Does the new code have its own tests, following Arrange, Act, Assert? If it fixes a defect, is there a regression test that failed before the fix?
4. Do the E1 tests still pass without changes? If a test had to change, does the description say why?
5. Do the branch name and the commits follow sections 2 and 3?
6. If it changes how PyKV is used, has the README been updated?
7. If it takes a shortcut, is there a new entry in [TECH_DEBT.md](TECH_DEBT.md)?

### Merge conflicts

If GitHub shows a conflict, the author of the branch resolves it:

```bash
git fetch
git merge origin/main        # 1. the conflict appears
git status                   # 2. see which files have it
# 3. edit the files: keep the right code and remove the markers
pytest --cov                 # 4. the tests decide if the resolution is right
git add <file> && git commit # 5. close the merge
```

Resolving is not choosing one side: it is leaving the code as it has to be, even if it mixes both. `git merge --abort` undoes everything if you get lost.

---

## 5. Issues and labels

| Label | When |
|-------|------|
| `defect` + `phase-2` | A defect found during phase 2: the code does something different from what the requirements say. |
| `requirement-change` | The client changes or adds a requirement. The change goes to the backlog, not to the middle of a task. |
| `decision` | A question that the team or the client has to decide. |

---

## 6. Releases with release-please

Release-please runs on every push to `main`. It reads the commits and keeps a release pull request open, `chore(main): release X.Y.Z`, with the next version and the changelog.

- **Do not merge the release pull request until the delivery is complete.** Merging it creates the tag (`v2.0.0` for E2), updates `CHANGELOG.md` and `version.txt`, and publishes the release.
- The team agrees on the delivery before merging it.
- E2 is the first release made with release-please. It is forced to `2.0.0` with an empty commit that has the footer `Release-As: 2.0.0`, because release-please does not read `v1.0` (it only has two numbers).
