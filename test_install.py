import json
import os
import tempfile
import unittest
from pathlib import Path

from install import FILES, ROOT, WSL_FILES, install


class InstallTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def test_preview_install_and_repeat(self):
        install(self.home)
        self.assertEqual(list(self.home.iterdir()), [])
        install(self.home, apply=True)
        for name in FILES:
            self.assertEqual((self.home / ("." + name)).read_bytes(), (ROOT / name).read_bytes())
        install(self.home, apply=True)
        self.assertFalse(list(self.home.glob(".ai-dotfiles-backup-*")))

    def test_wrapper_only_in_wsl(self):
        (name, destination), = WSL_FILES.items()
        target = self.home / destination
        install(self.home, apply=True, wsl=False)
        self.assertFalse(target.exists())
        install(self.home, apply=True, wsl=True)
        self.assertEqual(target.read_bytes(), (ROOT / name).read_bytes())
        if os.name == "posix":
            self.assertTrue(os.access(target, os.X_OK))

    def test_existing_settings_and_backup(self):
        claude = self.home / ".claude/settings.json"
        codex = self.home / ".codex/config.toml"
        claude.parent.mkdir()
        codex.parent.mkdir()
        original = b'{"theme":"dark","env":{"LOCAL":"keep"},"local":42}'
        claude.write_bytes(original)
        codex.write_bytes(b"# local hook decisions\n")
        install(self.home, apply=True)
        settings = json.loads(claude.read_bytes())
        self.assertEqual(settings["env"]["LOCAL"], "keep")
        self.assertEqual(settings["local"], 42)
        self.assertEqual(settings["theme"], "auto")
        self.assertEqual(codex.read_bytes(), b"# local hook decisions\n")
        backup, = self.home.glob(".ai-dotfiles-backup-*")
        self.assertEqual((backup / claude.name).read_bytes(), original)

    def test_local_hooks_stay_and_ours_is_replaced(self):
        claude = self.home / ".claude/settings.json"
        claude.parent.mkdir()
        local = {"matcher": "Bash", "hooks": [{"type": "command", "command": "python my_review_gate.py"}]}
        gate = {"type": "command", "command": "python ~/.claude/hooks/review_gate.py"}
        old, mixed = {"matcher": "Bash", "hooks": [gate]}, {"matcher": "Bash", "hooks": [gate, *local["hooks"]]}
        claude.write_text(json.dumps({"hooks": {"PreToolUse": [old, mixed], "Stop": [local]}}))
        install(self.home, apply=True)
        hooks = json.loads(claude.read_bytes())["hooks"]
        shared = json.loads((ROOT / "claude/settings.json").read_bytes())["hooks"]["PreToolUse"]
        self.assertEqual(hooks, {"PreToolUse": [local, *shared], "Stop": [local]})

    def test_invalid_settings_stop_before_any_writes(self):
        claude = self.home / ".claude/settings.json"
        claude.parent.mkdir()
        claude.write_bytes(b"{")
        with self.assertRaises(json.JSONDecodeError):
            install(self.home, apply=True)
        self.assertEqual(claude.read_bytes(), b"{")
        self.assertFalse((claude.parent / "CLAUDE.md").exists())

    def test_link_to_another_home(self):
        link = self.home / ".codex/AGENTS.md"
        link.parent.mkdir()
        target = self.home / "shared.md"
        target.write_text("unchanged")
        try:
            link.symlink_to(target)
        except OSError as error:
            self.skipTest(str(error))
        install(self.home, apply=True)
        self.assertTrue(link.is_symlink())
        self.assertEqual(target.read_text(), "unchanged")
