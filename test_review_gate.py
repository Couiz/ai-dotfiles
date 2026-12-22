import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from install import ROOT

SCRIPT = ROOT / "claude/hooks/review_gate.py"
spec = importlib.util.spec_from_file_location("review_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

REAL_GH = gate.gh
OLD, NEW = "a" * 40, "b" * 40
URL = "https://github.com/o/r/pull/5"


class GateTest(unittest.TestCase):
    def setUp(self):
        self.head, self.files, self.statuses, self.calls = OLD, ["src/app.py"], {}, []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.off = Path(tmp.name) / "off"
        for name, value in (("gh", self.fake_gh), ("OFF_SWITCH", self.off)):
            patch = mock.patch.object(gate, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def fake_gh(self, *args, cwd=None):
        self.calls.append((args, cwd))
        if args[:2] == ("pr", "view"):
            return json.dumps({"number": 5, "url": URL, "headRefOid": self.head, "baseRefName": "main"})
        path = next(arg for arg in args if arg.startswith("repos/"))
        if "/files" in path:
            return "\n".join(self.files)
        if "/statuses/" in path:
            context = next(arg for arg in args if arg.startswith("context=")).partition("=")[2]
            self.statuses.setdefault(path.rpartition("/")[2], []).append(context)
            return ""
        return "\n".join(self.statuses.get(path.split("/")[4], []))

    def run_hook(self, command, agent="claude", tool="Bash"):
        data = {"command": command} if isinstance(command, str) else command
        return gate.hook(agent, {"tool_name": tool, "tool_input": data, "cwd": os.getcwd()})

    def reason(self, *args, **kwargs):
        output = self.run_hook(*args, **kwargs)
        self.assertIsNotNone(output, args)
        self.assertEqual(output["hookSpecificOutput"]["permissionDecision"], "deny")
        return output["hookSpecificOutput"]["permissionDecisionReason"]

    def merge(self, sha=OLD):
        return f"gh pr merge 5 --squash --match-head-commit {sha}"

    def mark(self, sha, reviewer):
        with contextlib.redirect_stdout(io.StringIO()):
            gate.mark(URL, sha, reviewer)

    def test_review_then_new_commit(self):
        self.assertIn(f"--match-head-commit {OLD}", self.reason("gh pr merge 5 --squash"))
        self.assertIn(OLD, self.reason(self.merge()))
        self.mark(OLD, "claude")
        self.assertIsNone(self.run_hook(self.merge()))
        self.assertIsNone(self.run_hook(self.merge(), agent="codex"))
        for body in ("## Summary", "Fix #12"):
            self.assertIsNone(self.run_hook(f'gh pr merge 5 --body "{body}" --match-head-commit {OLD}'))
        self.assertIn("name the reviewed commit", self.reason("gh pr merge 5 --squash"))
        self.head = NEW  # GitHub refuses the old SHA from here on.
        self.assertIn(NEW, self.reason("gh pr merge 5 --squash"))
        self.assertIn(NEW, self.reason(self.merge(NEW)))

    def test_mark_refuses_bad_arguments(self):
        for args in ((URL, OLD, "me"), (URL, OLD[:7], "claude"), ("5", OLD, "claude")):
            with self.assertRaises(SystemExit):
                gate.mark(*args)
        self.assertEqual(self.statuses, {})

    def test_other_statuses_do_not_count(self):
        self.statuses[OLD] = ["review-gate/other", "ci"]
        self.assertIn("no recorded review", self.reason(self.merge()))

    def test_sensitive_changes_need_both(self):
        for name in ("src/auth/login.ts", "db/001.sql", "app/billing.py", "deploy/run.sh", ".github/workflows/ci.yml",
                     "src/AuthService.ts", "src/loginForm.tsx", "docker-compose.yml", "infra/main.tf",
                     "src/oauth2.py", "src/OAuth2Client.ts", "DBClient.py", "authenticate.ts", "schemas/user.ts"):
            with self.subTest(name):
                self.files, self.statuses = ["a.py", name], {}
                self.assertIn("both Claude and Codex", self.reason("gh pr merge 5"))
                self.mark(OLD, "claude")
                reason = self.reason("gh pr merge 5")
                self.assertIn("codex review --base origin/main", reason)
                self.assertNotIn("/code-review", reason)
                self.mark(OLD, "codex")
                self.assertIsNone(self.run_hook(self.merge()))
        for name in ("docs/auth.md", "src/author.py", "src/dbl.py", "src/sessional.py"):
            self.files, self.statuses = [name], {}
            self.assertNotIn("both Claude", self.reason("gh pr merge 5"))

    def test_finds_merges(self):
        for command in (
            "gh pr merge",
            "gh pr merge -s -d 5 2>&1 | tail -3",
            "cd . && gh pr merge 5 --auto && git pull",
            'cd "claude"\ngh pr merge 5',
            "gh pr merge 5 -t \"it's done\"",
            "gh.exe pr merge 5",
            "gh pr -R o/r merge 5", "gh pr --repo=o/r merge 5", "gh pr -Ro/r merge 5",
            "gh pr merge 5 -F - <<'EOF'\n## Summary\nit's merged, fixes #12\nEOF",
            "gh pr merge 5\n# sync\ngit pull", 'gh pr merge "5" -t "#12"',
        ):
            with self.subTest(command):
                self.assertIn("no recorded review", self.reason(command))

    def test_leaves_other_commands_alone(self):
        for command in (
            "ls", "git merge main", "gh pr view 5", "gh pr merge --help", "gh pr merge 5 --disable-auto",
            'git commit -m "Gate gh pr merge #12"', "rg 'gh pr merge' docs", "rg 'gh pr merge$' docs", "git commit -m 'merge", "",
            "grep -n 'gh pr merge' scripts/release.sh", "gh pr list --search merge", 'gh pr comment 5 -b "merge it"',
            "git commit -m 'Move gh pr merge' && git push # don't wait",
        ):
            with self.subTest(command):
                self.assertIsNone(self.run_hook(command))
        self.assertIsNone(self.run_hook({"file_path": "merge"}, tool="Edit"))
        self.assertIsNone(self.run_hook({"number": 5}, tool="mcp__t3-code__pull_request_read"))
        self.assertEqual(self.calls, [])

    def test_selector_repo_and_folder(self):
        for command in ("gh pr merge -R o/r --body 'x y' my-branch", "gh pr merge my-branch -Ro/r",
                        "gh pr merge -sb 'Ship it' my-branch --repo o/r",
                        "cd missing && gh pr merge my-branch \\\n  --repo=o/r"):
            with self.subTest(command):
                self.calls.clear()
                self.reason(command)
                args, cwd = self.calls[0]
                self.assertEqual(args[:5], ("pr", "view", "my-branch", "-R", "o/r"))
                self.assertIsNone(cwd)
        self.calls.clear()
        self.reason("cd claude && gh pr merge 5")
        self.assertEqual(Path(self.calls[0][1]), Path.cwd() / "claude")

    def test_unclear_merges(self):
        self.mark(OLD, "claude")
        self.calls.clear()
        for command in (
            "git push && gh pr merge 5", "git push\ngh pr merge 5", "gh pr create --fill; gh pr merge",
            "gh pr merge 5; gh pr merge 6", 'for n in 1 2; do gh pr merge "$n"; done', "timeout 9 bash -c 'gh pr merge 5'",
            "gh pr merge 5 --match-head-commit $(git rev-parse HEAD)", "gh pr merge 5 --match-head-commit abc1234",
            "/bin/bash -c 'gh pr merge 5'", 'powershell.exe -Command "gh pr merge 5"',
            "bash <<'EOF'\ngh pr merge 5\nEOF", 'out="$(cd x && gh pr merge 5 2>&1)"',
            'echo "$(gh pr merge 5)"', "timeout 9 gh pr merge 5 # don't wait",
            "echo 5 | xargs gh pr merge", "timeout 60 gh pr merge 5", "GH_TOKEN=$T gh pr merge 5",
            "until gh pr merge 5; do sleep 9; done", "if gh pr merge 5; then ls; fi", 'bash -lc "gh pr merge 5"',
            'x="$(gh pr merge 5)"', "$r = gh pr merge 5", "cd $DIR && gh pr merge 5", "cd missing && gh pr merge 5",
            "gh pr merge 5 -b 'oops", "GH_TOKEN=x gh pr merge 5", "echo gh pr merge 5",
            "# don't wait\ngh pr merge 5\n# it's done", "# merge now \\\ngh pr merge 5",
            "git commit -m $' it\\'s' && gh pr merge 5 -t 'Ship it'",
            'gh pr merge 5 -t "a;b" # --disable-auto', "git commit -m$'it\\'s' && gh pr merge 5 -t 'Ship it'",
            "gh pr merge 5 # no --disable-auto", f"gh pr merge 5 # --match-head-commit {OLD}",
            f"gh pr merge 5 --match-head-commit {OLD} && bash -c 'gh pr merge 6'", '"/usr/bin/gh" pr merge 5',
            f"gh pr merge 5 --match-head-commit {OLD}\ngh pr merge 6", "gh pr merge --help;gh pr merge 6",
            f"gh pr merge 5 --match-head-commit {OLD} -b `gh pr merge 6`",
            f'gh pr merge 5 --match-head-commit {OLD} -b "$(gh pr merge 6)"', "git commit -m $'it\\'s' && gh pr merge 5 -t 'Ship it'",
            'git commit -m "$(echo "Fix #12")" && gh pr merge 5', "git add issue\\ #1.txt && gh pr merge 5",
            "git commit -m $'it\\'s #1' && gh pr merge 5", 'echo \\" ; gh pr merge 5 ; echo \\"',
            "cat <<'EOF' | bash\ngh pr merge 5\nEOF", 'out="$(cd $(pwd) && gh pr merge 5)"', "x=`gh pr merge 5`",
        ):
            with self.subTest(command):
                self.assertIn("as its own command", self.reason(command))
        self.assertEqual(self.calls, [])

    def test_merge_tools(self):
        for tool, data, expected in (
            ("mcp__t3-code__pull_request_merge", {"number": 5, "repository": "o/r"}, ("5", "-R", "o/r")),
            ("mcp__t3-code__pull_request_merge", {"url": URL, "expectedHeadSha": OLD}, (URL, "--json")),
            ("mcp__x__merge_pull_request", {"repo": "o/r", "pull_number": 5}, ("5", "-R", "o/r")),
            ("mcp__github__merge_pull_request", {"owner": "o", "repo": "r", "pullNumber": 5}, ("5", "-R", "o/r")),
        ):
            with self.subTest(tool):
                self.calls.clear()
                self.assertIn(OLD, self.reason(data, tool=tool))
                self.assertEqual(self.calls[0][0][2:2 + len(expected)], expected)
        self.mark(OLD, "codex")
        done = {"number": 5, "repository": "o/r", "expectedHeadSha": OLD}
        self.assertIsNone(self.run_hook(done, tool="mcp__t3-code__pull_request_merge"))
        done["expected_head_sha"] = done.pop("expectedHeadSha")
        self.assertIsNone(self.run_hook(done, tool="mcp__codex_apps__github_merge_pull_request"))
        self.assertIn("as its own command", self.reason({}, tool="mcp__t3-code__pull_request_merge"))

    def test_powershell_paths(self):
        quoted = '& "C:\\Program Files\\GitHub CLI\\gh.exe" pr merge 5'
        self.assertIn("as its own command", self.reason(quoted, tool="PowerShell"))
        self.assertIn("as its own command", self.reason('iex "gh pr merge 5"', tool="PowerShell"))
        hidden = 'git -C "C:\\repo\\" status; gh pr merge 5 --body "x"'
        self.assertIn("as its own command", self.reason(hidden, tool="PowerShell"))
        with mock.patch.object(gate.os.path, "isdir", return_value=True):
            self.assertIn(OLD, self.reason("cd C:\\work\\repo; gh pr merge `\n  5", tool="PowerShell"))
        args, cwd = self.calls[0]
        self.assertEqual(args[2], "5")
        self.assertIn(r"C:\work\repo", cwd)

    def test_fails_open_with_a_warning(self):
        with mock.patch.object(gate, "gh", side_effect=OSError("no network")):
            output = self.run_hook("gh pr merge 5")
        self.assertEqual(list(output), ["systemMessage"])
        self.assertIn("no network", output["systemMessage"])

    def test_unknown_pull_request_is_not_an_outage(self):
        for stderr, expected in (("no pull requests found", gate.Unclear), ("HTTP 404: Not Found", gate.Unclear),
                                 ("could not resolve host: api.github.com", OSError)):
            result = subprocess.CompletedProcess([], 1, "", stderr)
            with self.subTest(stderr), mock.patch.object(gate.subprocess, "run", return_value=result):
                with self.assertRaises(expected):
                    REAL_GH("pr", "view")

    def test_off_switch(self):
        self.off.touch()
        for command in ("gh pr merge 5", "timeout 60 gh pr merge 5"):
            self.assertEqual(list(self.run_hook(command)), ["systemMessage"])
        self.assertIsNone(self.run_hook("ls"))


class CommandTest(unittest.TestCase):
    """Run the configured commands the way each client does."""

    def test_installed_commands(self):
        with tempfile.TemporaryDirectory() as home:
            target = Path(home, ".claude/hooks/review_gate.py")
            target.parent.mkdir(parents=True)
            target.write_bytes(SCRIPT.read_bytes())
            env = {**os.environ, "HOME": home, "USERPROFILE": home}
            shells = [["cmd", "/c"], ["powershell", "-NoProfile", "-Command"]] if os.name == "nt" else [["sh", "-c"]]
            for module in ("json", "runpy", "shlex"):
                Path(home, module + ".py").write_text("raise SystemExit('loaded from the project')")
            env["PYTHONPATH"] = home
            missing = {**env, "HOME": home + "x", "USERPROFILE": home + "x"}
            for name in ("claude/settings.json", "codex/hooks.json"):
                group, = json.loads((ROOT / name).read_text())["hooks"]["PreToolUse"]
                for tool in ("Bash", "mcp__t3-code__pull_request_merge", "mcp__github__merge_pull_request"):
                    self.assertTrue(re.search(group["matcher"], tool))
                self.assertFalse(re.search(group["matcher"], "Edit"))
                command = group["hooks"][0]["command"]
                for shell in shells:
                    with self.subTest("missing script must not block", name=name, shell=shell[0]):
                        line = f"{shell[0]} /c {command}" if shell[0] == "cmd" else [*shell, command]
                        code = subprocess.run(line, input="{}", env=missing, capture_output=True, text=True).returncode
                        self.assertNotIn(code, (0, 2))
                    for text, expected in (("git push && gh pr merge 5", "deny"), ("git status", "")):
                        with self.subTest(name=name, shell=shell[0], text=text):
                            event = {"tool_name": "Bash", "tool_input": {"command": text}, "cwd": home}
                            line = f"{shell[0]} /c {command}" if shell[0] == "cmd" else [*shell, command]
                            result = subprocess.run(line, input=json.dumps(event), env=env, cwd=home, capture_output=True, text=True)
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertIn(expected, result.stdout)
                            self.assertEqual(bool(expected), bool(result.stdout.strip()))


if __name__ == "__main__":
    unittest.main()
