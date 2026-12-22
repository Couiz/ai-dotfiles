"""Stop an agent from merging a pull request whose head commit has no recorded review.

  review_gate.py hook claude|codex                     PreToolUse hook, event on stdin
  review_gate.py mark <PR URL> <head SHA> claude|codex  record a finished review

A review is recorded as the commit status `review-gate/<reviewer>`, so both agents and
all devices see it, and a new commit starts without one. The gate fails open: when it
cannot reach GitHub or breaks, the merge goes ahead with a warning.
"""

import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

OFF_SWITCH = Path.home() / ".review-gate-off"
MERGE_TOOL = re.compile(r"^mcp__.*(merge_pull_request|pull_request_merge)$")
SENSITIVE = re.compile(
    r"(^|[/_.-])(o?auth|authn|authz|authentication|authorization|log-?in|sessions?|passwords?|permissions?|db|databases?|migrations?|schema|sql"
    r"|payments?|billing|checkout|stripe|invoices?|deploy[a-z]*|workflows|dockerfile|terraform)([/_.-]|$)",
    re.IGNORECASE,
)
DOCS = re.compile(r"\.(md|mdx|txt)$", re.IGNORECASE)
KEYWORDS = {"do", "then", "else", "!", "{", "time", "sudo", "command", "env", "exec", "nohup"}
SHELLS = {"bash", "sh", "zsh", "pwsh", "powershell"}
VALUE_FLAGS = {"-b", "--body", "-F", "--body-file", "-t", "--subject", "-A", "--author-email", "--match-head-commit"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE)
UNCLEAR = (
    "Merge stopped: the review gate cannot tell which pull request this is. "
    "Run `gh pr merge <number or URL>` with a literal value, one pull request per command."
)


class Unclear(Exception):
    """The command merges something, but not a pull request we can name."""


def gh(*args, cwd=None, env=None):
    result = subprocess.run(
        ["gh", *args], cwd=cwd, env={**os.environ, **(env or {})}, timeout=8,
        capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
    )
    if result.returncode:
        raise OSError(result.stderr.strip() or "gh failed")
    return result.stdout


def split(command, escapes):
    """Split shell text into simple commands, each a list of words."""
    lexer = shlex.shlex(HEREDOC.sub(r"\3", command), posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    if not escapes:
        lexer.escape = ""
    commands = [[]]
    for word in lexer:
        if word and not word.strip(";&|()\n"):
            commands.append([])
        else:
            commands[-1].append(word)
    return [words for words in commands if words]


def find_merges(command, cwd, escapes=True):
    """Return (selector, repo, cwd, env) for every `gh pr merge` in a shell command."""
    if "merge" not in command:
        return []
    try:
        commands = split(command, escapes)
    except ValueError:
        if re.search(r"(^|[;&|(\n])\s*gh(\.exe)?\s+pr\s+merge\b", command):
            raise Unclear from None
        return []

    merges = []
    for words in commands:
        env = {}
        while words and (words[0] in KEYWORDS or re.match(r"^\w+=", words[0])):
            word = words.pop(0)
            if "=" in word:
                name, _, env[name] = word.partition("=")
        if not words:
            continue
        program = re.split(r"[/\\]", words[0])[-1].lower().removesuffix(".exe")
        if program in ("cd", "pushd", "set-location") and len(words) > 1:
            target = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", words[-1]) if os.name == "nt" else words[-1]
            cwd = os.path.join(cwd, os.path.expanduser(target))
        elif program in SHELLS:
            for flag, script in zip(words[1:], words[2:]):
                if re.fullmatch(r"-\w*c|-command", flag, re.IGNORECASE):
                    merges += find_merges(script, cwd, escapes)
                    break
        elif program in ("xargs", "timeout") and re.search(r"\bgh(\.exe)? pr merge\b", " ".join(words)):
            raise Unclear
        elif program == "gh":
            merge = parse_gh(words[1:])
            if merge:
                merges.append((*merge, cwd, env))
    return merges


def parse_gh(words):
    """Return (selector, repo) when the arguments of gh are a pull request merge."""
    names, repo = [], None
    words = iter(words)
    for word in words:
        if word in ("-h", "--help", "--disable-auto"):
            return None
        if word in ("-R", "--repo"):
            repo = next(words, None)
        elif word.startswith("--repo="):
            repo = word.partition("=")[2]
        elif word in VALUE_FLAGS or re.fullmatch(r"\d*(>>?|<)", word):
            next(words, None)
        elif not re.match(r"-|\d*[<>]", word):
            names.append(word)
    return (names[2] if len(names) > 2 else None, repo) if names[:2] == ["pr", "merge"] else None


def tool_merge(data, cwd):
    """Return the merge requested through an MCP tool."""
    if data.get("url"):
        return data["url"], None, cwd, {}
    number = next((data[key] for key in ("number", "pullNumber", "pull_number", "pr_number") if data.get(key)), None)
    repo = next((data[key] for key in ("repository", "repository_full_name", "repo_full_name") if data.get(key)), None)
    if not repo and data.get("owner") and data.get("repo"):
        repo = f"{data['owner']}/{data['repo']}"
    if not number:
        raise Unclear
    return str(number), repo, cwd, {}


def reviewers_of(repo, sha):
    """Return who reviewed exactly this commit."""
    names = gh("api", f"repos/{repo}/commits/{sha}/status?per_page=100",
               "--jq", '.statuses[] | select(.state == "success") | .context')
    return {name.removeprefix("review-gate/") for name in names.split() if name.startswith("review-gate/")}


def view(selector, repo, cwd, env):
    args = ["pr", "view", *([selector] if selector else []), *(["-R", repo] if repo else [])]
    return json.loads(gh(*args, "--json", "number,url,headRefOid,baseRefName", cwd=cwd, env=env))


def check(agent, selector, repo, cwd, env):
    """Return why this merge must wait, or None when the head commit is reviewed."""
    if any(mark in part for part in (selector or "", repo or "", "" if repo or "://" in (selector or "") else cwd)
           for mark in "$`"):
        return UNCLEAR
    pull = view(selector, repo, cwd, env)
    slug, sha, base = "/".join(pull["url"].split("/")[3:5]), pull["headRefOid"], pull["baseRefName"]
    files = gh("api", "--paginate", f"repos/{slug}/pulls/{pull['number']}/files?per_page=100", "--jq", ".[].filename")
    sensitive = [name for name in files.splitlines() if SENSITIVE.search(name) and not DOCS.search(name)]
    done = reviewers_of(slug, sha)
    other = "codex" if agent == "claude" else "claude"
    missing = [name for name in (agent, other) if name not in done] if sensitive else ([] if done else [agent])
    if not missing:
        return None

    level = "high" if sensitive else "low"
    how = {
        "codex": f"`codex review --base origin/{base}`",
        "claude": f"the code-review skill with `{level} origin/{base}...HEAD`" if agent == "claude"
        else f"`claude -p \"/code-review {level} origin/{base}...HEAD\"`",
    }
    reason = f"Merge stopped: pull request #{pull['number']} has no recorded review of its head commit {sha}."
    if sensitive:
        reason += f" It touches auth, database, payment or deploy files (such as {sensitive[0]}), so both Claude and Codex must review it."
    return "\n".join([
        reason,
        "1. Check out that commit and run " + " and ".join(how[name] for name in missing) + ".",
        "2. Fix the real findings and push. After a push, review the new commits too and use the new head SHA below.",
        "3. Record each finished review:",
        *(f'   python "$HOME/.claude/hooks/review_gate.py" mark {pull["url"]} {sha} {name}' for name in missing),
        "4. Retry the merge.",
        "Never record a review that did not run, and do not merge another way. Only the user may skip this: "
        "they merge it themselves or create the file ~/.review-gate-off.",
    ])


def hook(agent, event):
    """Return the hook output for a PreToolUse event, or None to stay out of the way."""
    tool, data, cwd = event.get("tool_name", ""), event.get("tool_input") or {}, event.get("cwd") or os.getcwd()
    try:
        if MERGE_TOOL.search(tool):
            merges = [tool_merge(data, cwd)]
        elif tool in ("Bash", "PowerShell"):
            powershell = tool == "PowerShell" or (os.name == "nt" and agent == "codex")
            merges = find_merges(data.get("command") or "", cwd, escapes=not powershell)
        else:
            return None
        if not merges:
            return None
        if OFF_SWITCH.exists():
            return {"systemMessage": f"Review gate is off. Delete {OFF_SWITCH} to turn it on."}
        reasons = [reason for merge in merges if (reason := check(agent, *merge))]
    except Unclear:
        reasons = [UNCLEAR]
    except Exception as error:
        return {"systemMessage": f"Review gate could not check this merge and let it through: {error}"}
    if not reasons:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": "\n\n".join(reasons),
    }}


def mark(url, sha, reviewer):
    if reviewer not in ("claude", "codex"):
        sys.exit("The reviewer must be claude or codex.")
    pull = view(url, None, None, None)
    if pull["headRefOid"] != sha:
        sys.exit(f"Not recorded: the head is now {pull['headRefOid']}. Review the new commits first.")
    slug = "/".join(pull["url"].split("/")[3:5])
    gh("api", f"repos/{slug}/statuses/{sha}", "-f", "state=success",
       "-f", f"context=review-gate/{reviewer}", "-f", f"description=Code review finished by {reviewer}")
    print(f"Recorded: {reviewer} reviewed #{pull['number']} at {sha}.")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["hook", ("claude" | "codex") as name]:
            output = hook(name, json.load(sys.stdin.buffer))
            if output:
                print(json.dumps(output))
        case ["mark", link, commit, name]:
            mark(link, commit, name)
        case _:
            sys.exit(__doc__)
