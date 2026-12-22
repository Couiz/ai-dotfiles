"""Install the portable files. Preview by default."""

import argparse
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = (
    "claude/CLAUDE.md", "claude/settings.json", "claude/hooks/review_gate.py",
    "codex/AGENTS.md", "codex/config.toml", "codex/hooks.json",
)
WSL_FILES = {"wsl/wsb.exe": ".local/bin/wsb.exe"}
IS_WSL = "microsoft" in platform.release().lower()


def merge(current, settings):
    """Update shared Claude preferences without dropping device-specific keys."""
    result = current.copy()
    for key, value in settings.items():
        if isinstance(value, dict):
            value = merge(current.get(key, {}), value)
        elif isinstance(value, list):
            value = local_hooks(current.get(key, [])) + value
        result[key] = value
    return result


def local_hooks(groups):
    """Drop an earlier version of the review gate and keep every other hook."""
    result = []
    for group in groups:
        hooks = [hook for hook in group["hooks"] if "/.claude/hooks/review_gate.py" not in hook.get("command", "")]
        if hooks:
            result.append({**group, "hooks": hooks})
    return result


def install(home, apply=False, wsl=IS_WSL):
    home = home.resolve()
    files = {name: "." + name for name in FILES} | (WSL_FILES if wsl else {})
    changes = []
    for name, destination in files.items():
        target = home / destination
        if target.is_symlink() or target.resolve() != target:
            print("Skip link:", name)
            continue

        content = (ROOT / name).read_bytes()
        before = target.read_bytes() if target.exists() else None
        if target.suffix == ".toml":
            tomllib.loads(content.decode())
            if before is not None and before != content:
                print("Keep local Codex settings. Compare codex/config.toml manually.")
                continue
        if target.suffix == ".json":
            settings = json.loads(content)
            if before is not None:
                current = json.loads(before)
                updated = merge(current, settings)
                if updated == current:
                    continue
                content = (json.dumps(updated, indent=2, ensure_ascii=False) + "\n").encode()
        if before != content:
            print("Update" if before is not None else "Create", name)
            changes.append((target, before, content))

    if not apply or not changes:
        print("Preview only. Use --apply to write." if changes else "Nothing to write.")
        return

    backup = None
    for target, before, content in changes:
        if before is not None:
            if backup is None:
                backup = Path(tempfile.mkdtemp(prefix=".ai-dotfiles-backup-", dir=home))
                print("Backup:", backup.name)
            (backup / target.name).write_bytes(before)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            f.write(content)
        if content.startswith(b"#!"):
            Path(f.name).chmod(0o755)
        Path(f.name).replace(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write changes and back up originals")
    try:
        subprocess.run([shutil.which("python") or "python", "-c", "import sys; sys.exit(sys.version_info < (3, 11))"], check=True)
    except (OSError, subprocess.CalledProcessError):
        sys.exit("The review gate needs `python` 3.11+ on PATH. On Ubuntu, install python-is-python3.")
    install(Path.home(), parser.parse_args().apply)
