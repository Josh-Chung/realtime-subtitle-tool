---
id: git-workflow
scope: "Git conventions: commit format, branch naming, merge strategy, PR rules, updating from the remote, repo init templates"
read-when: "Session start in a repo with a remote, and any git operation (commit, branch, merge, push, PR, repo init)"
depends-on: []
priority: P0
tags: [git, workflow, commits, branches, pr]
---

# Git Workflow (Solo + Team)

**Dual-track:** Solo (speed + safety) and Team (+ branch protection, review). Both follow the Shared Core. If no clear statement, default to Team mode.

**Entry Point:** 

- Git commit: Save changes (make a commit) frequently. **One commit = one meaningful action** -- code creation, modification, deletion, bug fix, doc update, or config change -> `GIT_WORKFLOW.md` full through
- Git / repo init -> `GIT_WORKFLOW.md` - `A.2`
- Pull Request template: Create PR in none PR template repo or init PR template -> `GIT_WORKFLOW.md` - `A.2.3`
- Init `CHANGELOG.md` -> `GIT_WORKFLOW.md` - `A.2.2`
- Init `.gitignore` -> `A.2.1`
- First git operation of a session, cutting a branch from `main`, merging into `main`, or pushing -> `GIT_WORKFLOW.md` - `A.9`

---

## Part A - Shared Core (Both Modes)

Rules that apply in both Solo and Team mode.

**Git boundary (governs every rule in this file, both modes):** push, merge,
and branch deletion are user-approved actions. The agent proposes the action
and names the exact command; the user runs or approves it. Where a rule below
reads "push", "merge", or "delete the branch", read it as "propose it, then act
on approval" -- never as licence to act unprompted. Local-only work (branch,
stage, commit) needs no approval and should stay frequent.

**Exception -- updating from the remote (A.9):** `git fetch`, and a
fast-forward of a clean branch to commits the remote already has, need no
approval: they lose nothing and create nothing. Report what came in. A rebase
or a real merge is not a fast-forward and keeps the approval step.

### A.0 Default Branch Name Convention

Detect the repo's actual default branch name once per session; never assume `main`.

Detection order:

1. `git symbolic-ref --short refs/remotes/origin/HEAD` (strip the `origin/` prefix from the output).
2. If that fails and `gh auth status` succeeds: `gh repo view --json defaultBranchRef -q .defaultBranchRef.name`.
3. If both fail: if exactly one of `main` / `master` / `trunk` exists locally, use it.
4. If still ambiguous: ask the user once and cache the answer for the session.

Throughout this document, `main` refers to the detected default branch. Never assume the name, and never create a branch named `main` just because these rules mention it.

### A.1 Branch Deletion Protection

Prevents accidental deletion of critical branches.

**Never delete:** `main`, or the branch you are on.

**A branch with unmerged commits:** never delete it on your own initiative --
only when the user explicitly asks for that branch by name. Before deleting,
report what is on it and whether that work already exists elsewhere;
afterwards, give the tip SHA, because `git branch -D` is recoverable from the
reflog only while someone still knows it.

### A.2 Repository Initialization

Scaffold every new repo with these files before the first commit:

```
+-- README.md          # Project overview and quick-start
+-- .gitignore         # Ignore rules (generate via gitignore.io)
+-- CHANGELOG.md       # If define in entry instruction
+-- LICENSE            # Open-source license if applicable
+-- CONTRIBUTING.md    # How collaborators participate
+-- .github/
    +-- PULL_REQUEST_TEMPLATE.md          # PR template
    +-- ISSUE_TEMPLATE/                   # Issue templates
    +-- workflows/
        +-- ci.yml                        # Github Actions if applicable
```

#### A.2.1 `.gitignore` rules

- **Python:** ignore `__pycache__/`, `*.pyc`, `.venv/`, `.env`.
- **Node:** ignore `node_modules/`, `dist/`, `.env`.
- **Agent workflow files:** ignore `CLAUDE.md`, `GEMINI.md`, `AGENTS.md`, `MEMORY.md`, `workflow-references` default, except user customize.
- **Agent temp files:** ignore the temp directory used for scratch work (default `.tmp/`) so nothing a clear pass (A.8) would delete can ever be committed.
- **Security (universal):** never commit secret files such as `.env`, API keys, signed certs, or local credential dumps.
- Create the `.gitignore` **before the first commit** so secrets cannot leak into history.

#### A.2.2 `CHANGELOG.md` template

If defined in entry instruction, put the template below in `CHANGELOG.md`:

```markdown
# <repo name> - Project Changelog

All changes are recorded here in reverse-chronological order (most recent first).
Format follows the Change Logging Rule in the project root agent workflow file
(`CLAUDE.md` / `AGENTS.md` / `GEMINI.md`).

Max 50 entries or 32,768 bytes, whichever comes first. The entry count is
derived by counting `###` entry headers under `## Changelog` - there is no
manual counter to maintain. Before prepending a new entry, check both limits:
while the count is 50 or more, or the file is 32,768 bytes or larger, delete
the oldest entry at the bottom first.

---

## Changelog

```

#### A.2.3 PR template

Put PR template below at `.github/PULL_REQUEST_TEMPLATE.md`.
If create PR on a repo without a PR template, use this one.

```markdown
## Summary
<!-- What does this PR do? -->

## Type of change
- [ ] feat
- [ ] fix
- [ ] docs
- [ ] refactor
- [ ] test
- [ ] chore

## Testing
- [ ] Checks run, each reported with its rung (A-check / O-check / J-check)
- [ ] Every new or changed rule has a check that was seen failing first

## Related issues
Closes #

## Screenshots (if UI change)
```

### A.3 Commit Message Format

Conventional Commits format for all commits; aligns git history with CHANGELOG.md. This is the same format required by the project's `CHANGELOG.md` rule, keeping git history and changelog aligned.

**Format:**

```
<type>(<scope>): <short description in imperative mood, <=72 chars>

[optional body: explain what and why, not how]

[optional footer: related issue, breaking change]
```

**Allowed types:**

| Type | Use for |
|------|---------|
| `feat` | New feature |
| `fix` | Bug fix |
| `refactor` | Refactor that is not a feat or a fix |
| `docs` | Documentation only |
| `test` | Add or change tests |
| `chore` | Build, deps, tooling, housekeeping |

**Good examples:**

```
feat(auth): add JWT token refresh mechanism
fix(cart): correct item count on page reload
docs(readme): update installation steps

fix(login): handle empty password error

Closes #42
```

**Bad examples - avoid:**

```
git commit -m "fix bug"
git commit -m "update"
git commit -m "aaa"
```

**Golden rules:**
- Imperative mood: "add", not "added" or "adds".
- Describe **what** and **why**, not how. The diff already shows how.
- Subject line <=72 characters. Wrap the body at ~100.

### A.4 Branch Naming Convention

Kebab-case, short, no personal identifiers (no `josh/...`).

| Purpose | Format | Example |
|---------|--------|---------|
| New feature | `feature/<short-description>` | `feature/user-login` |
| Bug fix | `fix/<short-description>` | `fix/login-redirect` |
| Documentation | `docs/<short-description>` | `docs/api-guide` |
| Refactor | `refactor/<short-description>` | `refactor/auth-module` |
| Urgent prod fix | `hotfix/<short-description>` | `hotfix/payment-crash` |

### A.5 Branches Have Short Lives

Each branch delivers one logical change, then gets deleted.

| Condition | Action |
|-----------|--------|
| Branch merged into `main` | Propose deleting the branch; delete on approval |
| User is working on a misnamed branch | Prompt user: ship it or rebase onto current `main` |
| Branch ready to merge into `main` | Every accumulated check passes, or each failure is recorded FAILED or BLOCKED with its reason. Run the A-checks with `sh scripts/check-artifact.sh <package>` |

### A.6 Push to a Remote (Backup)

Push local work to the remote once tests pass or the user declares done.
**The agent proposes the push; the user runs or approves it** (Git boundary).

| Condition | Action |
|-----------|--------|
| Before proposing any push | Update from the remote first (A.9): a branch that is behind or diverged is brought up to date before the push is proposed |
| Every accumulated check passed OR user says work is done | Propose the push; push to remote (GitHub/GitLab) on approval |
| Local repo has no remote configured | Prompt user to connect a remote |

### A.7 Core Pull Request Rules

Rules applying to every PR regardless of Solo/Team mode.

| Condition | Action |
|-----------|--------|
| Before creating a PR | Ask user if any issue links to this PR; if yes, add `Closes #<n>` |
| PR diff exceeds ~400 lines | Split into smaller PRs where possible |
| PR title | Use Conventional Commits format (same as A.3) |
| Merge strategy | Default: **Squash and Merge** |

### A.8 Temp File Clearing (Commit Gate + Task End)

Scratch files never enter history and never outlive the task.

| Condition | Action |
|-----------|--------|
| Before every commit | Delete the temp files this run created (default location `.tmp/`), then read `git status --porcelain`: a staged temp path is unstaged (`git restore --staged <path>`) and deleted before the commit |
| Task finished (with or without a commit) | Run the same clear pass; report what was removed, or state that none were created |
| A stray file this run did not create | Never delete it -- list it and ask the user |
| Deliverables, source, docs, `MEMORY.md` | Never temp; the clear pass never touches them |

### A.9 Update From the Remote Before Building on a Branch

Another device or session can push to the remote at any time. Work built on an
out-of-date copy of a branch starts from an old commit, and the gap surfaces
late -- as a rejected push or a merge conflict. Compare with the remote at
every moment new work gets its base.

**When:** the first git operation of a session; before cutting a branch from
`main`; before merging into `main`; before proposing a push. The comparison
runs on the branch about to be built on, merged into, or pushed -- `<branch>`
below. No remote configured: skip this section (A.6 covers it).

**Compare (read-only):**

```
git fetch --prune origin
git rev-list --left-right --count <branch>...origin/<branch>
```

The output is `<ahead> <behind>`: commits only here, then commits only on the
remote. "Clean" below means `git status --porcelain --untracked-files=no`
prints nothing.

| State | Action |
|-------|--------|
| `0 0` -- up to date | Proceed |
| `N 0` -- ahead only | Proceed; the N commits are unpushed (A.6) |
| `0 N` -- behind, clean | Fast-forward, no approval needed (Git boundary): `git merge --ff-only origin/<branch>` on `<branch>`, or `git fetch origin main:main` to move `main` while another branch is checked out (it refuses anything but a fast-forward). Report the incoming commits, then proceed |
| `0 N` -- behind, uncommitted changes | Stop. Report the incoming commits (`git log --oneline <branch>..origin/<branch>`) and the changed files; propose committing first, then the fast-forward. Never stash or discard changes on your own initiative |
| `N M` -- diverged | Stop and report both sides (`git log --oneline origin/<branch>..<branch>` and `git log --oneline <branch>..origin/<branch>`). Count the local commits no remote has: `git rev-list --count <branch> --not --remotes`. Equal to N: propose `git rebase --rebase-merges origin/<branch>`, which replays them on the newest remote commit. Fewer than N: some are already pushed to another branch, and a rebase would copy them -- propose `git merge origin/<branch>` instead. Act on approval |
| A local branch cut from an older `main` | After `main` is current: unpushed, propose `git rebase main`; already pushed, leave it -- the merge into `main` (B.1) brings it up to date |
| A rebase or merge stops on a conflict | Stop and list the conflicting files; never resolve one without showing it. `git rebase --abort` or `git merge --abort` returns to the state before |
| `git fetch` fails (offline, no access) | Say so: the remote state is unknown. Local work may continue; compare again before any merge or push |
| A push is rejected (`fetch first` or `non-fast-forward`) | The remote moved since the last comparison: run this section again. Never force-push |

**Never:** a plain `git pull` (on a diverged branch it can create an unplanned
merge commit -- use the comparison and the table above), or `git push --force`
to `main`.

**Per-device setup (the user, once per machine):** `git config --global pull.ff only`
-- a manual `git pull` then refuses instead of creating a merge commit.

---

## Part B - Solo Mode

Solo mode trades review ceremony for speed while preserving history safety.

### B.1 Merging in Solo Mode

| Condition | Action |
|-----------|--------|
| >= 400 lines changed AND logical change complete | After commit, prompt user: create a PR or merge directly |
| Merging to `main` | Update `main` from the remote (A.9), ask once, then `git merge --no-ff <branch>` (visible merge bubble) |
| After merge completes | Propose pushing `main` and deleting the merged branch; both on approval |

### B.2 What Solo Mode Deliberately Skips

Solo mode omits these Team-mode requirements:

- Branch protection on `main`
- Mandatory PR + reviewer
- Required CI checks

**Graduation rule:** if a Solo project adds a second contributor, enable Part C **before** the new contributor's first commit lands.

---

## Part C - Team Mode

Adds review, protection, and CI on top of the Shared Core.

### C.1 Branch Strategy: GitHub Flow

All changes reach `main` through a Pull Request; `main` is always deployable.

```
main                    # Always deployable
+-- feature/user-login
+-- fix/header-bug
+-- docs/update-readme
```

| Rule | Detail |
|------|--------|
| `main` is protected | No direct pushes |
| Every change via PR | Feature/fix/docs branches merge through Pull Request |
| Short-lived branches | Delete on merge |

### C.2 Branch Protection on `main`

Prompt user to configure branch protection when a remote is first connected.

| Condition | Action |
|-----------|--------|
| Remote connected AND (public repo OR GitHub Pro) | Prompt user (in their language) to configure branch protection: **Settings -> Branches -> Branch protection rule** -- require PR, require 1 approval, require status checks, require up-to-date, disallow bypass |
| Second contributor joining | Protection must be enabled **before** their first commit |

### C.3 Team Mode PR Rules

| Condition | Action |
|-----------|--------|
| >= 400 lines changed AND logical change complete | After commit, prompt user to create a Pull Request |
| PR ready to merge | Require at least **1 approving review** |
| Team grows past 4 contributors | Increase required approvals to 2 |
| Author wants to merge own PR | Block unless repo has explicit "trivial-docs-self-merge" carve-out AND PR qualifies (exception: repo owner) |
