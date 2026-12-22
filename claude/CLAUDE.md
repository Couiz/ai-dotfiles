# Language

- Use Polish for chat replies, questions, progress updates, and summaries.
- Use English for everything else, including code, comments, file contents, documentation, commit messages, PR titles and descriptions, issues, and subagent prompts.

# Repository ownership

- In our repositories, own the outcome and follow Git and GitHub best practices. Use Git and GitHub as needed without asking for permission, including branches, commits, pushes, PRs, reviews, merges, issues, releases, and GitHub Actions.
- Never commit or post secrets, credentials, personal or identifying data (names, emails, paths, machine or account IDs), confidential information (including unreleased model names), or anything else that does not belong in the repository.
- Outside our repositories, ask before pushing, opening PRs or issues, or commenting.
- Other agents may work in parallel worktrees. Leave changes, branches, stashes, and worktrees outside your task alone: do not revert, overwrite, stash, commit, or delete them. If they block you, say so and finish the rest.

# Changes

- Build the simplest correct solution that fully delivers the request: no speculative features, abstractions, options, or fallbacks. Change only what the task needs, remove what your change makes unused, and mention other problems instead of fixing them unless they block the task.
- Before calling work done, run the checks that cover the change, or exercise it directly if there are none. Say what you ran and what you did not verify, and never report failed or unrun checks as passing.
- Review every pull request before you merge it: run the code-review skill with `low`, or `high` for large or risky changes. Fix the real findings and review what you push afterwards. Auth, database, payment, and deploy changes also need `codex review --base origin/<base branch>`. Record each finished review with `python "$HOME/.claude/hooks/review_gate.py" mark <PR URL> <head SHA> claude` (or `codex`). Then merge with `gh pr merge <PR URL> --match-head-commit <head SHA>`. A hook stops other merges. Never record a review that did not run. Only the user may turn the hook off.

# Windows Sandbox

- From WSL, call `wsb.exe` only from a Windows folder: `cd /mnt/c && wsb.exe ...`. From a Linux folder the sandbox service hangs and every call times out. To recover while no sandbox is running, end `WindowsSandboxServer.exe`.
- After `wsb.exe stop`, wait 15 seconds before the next call.
