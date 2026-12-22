# ai-dotfiles

Personal Claude Code and Codex defaults for Windows and WSL. Use Python 3.11+ in each system, available as `python`. No packages to install.

## Install or update

1. Clone this repo on each device. For updates, run `git pull --ff-only`.
2. Run `python install.py` from the checkout to preview changes.
3. Close the clients and run `python install.py --apply` to write the files. Use `python3` in WSL if needed.

Edit these files directly in Git. The installer only copies from the repo to the current user's home.

| Source | Destination | If it exists |
| --- | --- | --- |
| [Claude instructions](claude/CLAUDE.md) | `~/.claude/CLAUDE.md` | Back up and replace |
| [Claude settings](claude/settings.json) | `~/.claude/settings.json` | Back up and merge. Shared values win, other keys stay local |
| [Codex instructions](codex/AGENTS.md) | `~/.codex/AGENTS.md` | Back up and replace |
| [Review gate](claude/hooks/review_gate.py) | `~/.claude/hooks/review_gate.py`, used by both agents | Back up and replace |
| [Codex hooks](codex/hooks.json) | `~/.codex/hooks.json` | Back up and merge. Local hooks stay |
| [Windows Sandbox wrapper](wsl/wsb.exe) | `~/.local/bin/wsb.exe`, only in WSL | Back up and replace |
| [Codex defaults](codex/config.toml) | `~/.codex/config.toml` | Leave untouched. Copy desired settings manually to preserve MCP and hook trust |

The installer skips symlinks, including WSL links to Windows. For independent settings, use regular files in each home. To undo an update, copy the originals from the printed `.ai-dotfiles-backup-*` folder in your home back to the destinations above. Keep backups private.

## Review gate

An agent cannot merge a pull request until its head commit has a recorded review. The hook covers `gh pr merge` and the pull request merge tools of T3 Code and GitHub MCP servers. When it stops a merge, it tells the agent what to run. The merge must be its own command and name the reviewed commit with `--match-head-commit`, so GitHub refuses it when a newer commit arrives. Changes to auth, database, payment, or deploy files need a review from both Claude and Codex.

A review is recorded as the commit status `review-gate/claude` or `review-gate/codex`. A new commit has no status, so it needs a new review.

- **Codex setup**: Codex skips new hooks until you trust them. Run `codex`, type `/hooks`, and trust the hook from `hooks.json`. Repeat this in each system and after the hook changes.
- **Merge without a review**: merge on GitHub or in your own terminal. The hook only sees agents.
- **Turn off for all agents**: create an empty `~/.review-gate-off` file. Delete it to turn the gate on again.
- **When something breaks**: if GitHub is unreachable, or Python or the hook fails, the merge is not blocked. A failed check shows a warning.
- **Mentions**: a command that only mentions `gh pr merge` next to `$(...)`, a heredoc, a shell name, or a real merge is also stopped. Put the text in a file instead.
- **Limits**: this is a reminder, not a security boundary. It does not verify that a recorded review ran, and it does not see `gh api` merges, merges inside scripts, a changed base branch, direct pushes, or commits added after `gh pr merge --auto`.

## Windows Sandbox in WSL

The wrapper runs the real `wsb.exe` from `/mnt/c`, because a call from a Linux folder hangs the sandbox service. It also waits until 15 seconds have passed since the last `wsb.exe stop`. Each time it steps in, it prints one line to stderr, so agents learn the rule. `~/.local/bin` must come before the Windows folders in `PATH`. A call with the full Windows path skips the wrapper.

## Device setup

Sign in, set up MCP, and install plugins locally. The Codex plugins used here are GitHub, Codex Security, and i-have-adhd. For [i-have-adhd](https://github.com/ayghri/i-have-adhd), use the official plugin in each client. To opt in to always-on mode, create an empty `~/.claude/.i-have-adhd-always` file and review the plugin hook in Codex with `/hooks`.

Keep credentials, personal identifiers, model selections, and machine-specific settings out of Git. Review `git diff --staged` before committing.
