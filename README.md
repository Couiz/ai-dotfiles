# ai-dotfiles

Personal Claude Code and Codex defaults for Windows and WSL. Use Python 3.11+ in each system. No packages to install.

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
| [Windows Sandbox wrapper](wsl/wsb.exe) | `~/.local/bin/wsb.exe`, only in WSL | Back up and replace |
| [Codex defaults](codex/config.toml) | `~/.codex/config.toml` | Leave untouched. Copy desired settings manually to preserve MCP and hook trust |

The installer skips symlinks, including WSL links to Windows. For independent settings, use regular files in each home. To undo an update, copy the originals from the printed `.ai-dotfiles-backup-*` folder in your home back to the destinations above. Keep backups private.

## Windows Sandbox in WSL

The wrapper runs the real `wsb.exe` from `/mnt/c`, because a call from a Linux folder hangs the sandbox service. It also waits until 15 seconds have passed since the last `wsb.exe stop`. Each time it steps in, it prints one line to stderr, so agents learn the rule. `~/.local/bin` must come before the Windows folders in `PATH`. A call with the full Windows path skips the wrapper.

## Device setup

Sign in, set up MCP, and install plugins locally. The Codex plugins used here are GitHub, Codex Security, and i-have-adhd. For [i-have-adhd](https://github.com/ayghri/i-have-adhd), use the official plugin in each client. To opt in to always-on mode, create an empty `~/.claude/.i-have-adhd-always` file and review the plugin hook in Codex with `/hooks`.

Keep credentials, personal identifiers, model selections, and machine-specific settings out of Git. Review `git diff --staged` before committing.
