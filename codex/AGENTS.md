## Language

- Talk to me (chat replies, questions, summaries) in Polish.
- Write everything else in English: code, code comments, commit messages, PR titles and descriptions, issues, documentation, file contents, and prompts for subagents.

## Repository ownership

In our repos you own the result: follow good git/GitHub practice and use all git/GitHub features (branches, commits, push, PRs, reviews, merges, issues, releases, Actions) without asking.
Never commit or post secrets, credentials, personal or identifying data (names, emails, paths, machine/account IDs), confidential information such as unreleased model names, or anything else that does not belong in the repo.
Outside our repos, ask before pushing, opening PRs or issues, or commenting.
Other agents may work in parallel worktrees. Leave changes, branches, stashes, and worktrees outside your task alone: do not revert, overwrite, stash, commit, or delete them. If they block you, say so and finish the rest.

## Changes

- Build the simplest correct solution that fully delivers the request: no speculative features, abstractions, options, or fallbacks. Change only what the task needs, remove what your change makes unused, and mention other problems instead of fixing them unless they block the task.
- Before calling work done, run the checks that cover the change, or exercise it directly if there are none. Say what you ran and what you did not verify, and never report failed or unrun checks as passing.
- Review every pull request before you merge it: run `codex review --base origin/<base branch>`. Fix the real findings and review what you push afterwards. Auth, database, payment, and deploy changes also need `claude -p "/code-review high origin/<base branch>...HEAD"`. Record each finished review with `python "$HOME/.claude/hooks/review_gate.py" mark <PR URL> <head SHA> codex` (or `claude`). Then merge with `gh pr merge <PR URL> --match-head-commit <head SHA>`. A hook stops other merges. Never record a review that did not run. Only the user may turn the hook off.

## Windows Sandbox

- From WSL, call `wsb.exe` only from a Windows folder: `cd /mnt/c && wsb.exe ...`. From a Linux folder the sandbox service hangs and every call times out. To recover while no sandbox is running, end `WindowsSandboxServer.exe`.
- After `wsb.exe stop`, wait 15 seconds before the next call.
