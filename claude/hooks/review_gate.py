"""Stop an agent from merging a pull request whose head commit has no recorded review.

  review_gate.py hook claude|codex                     PreToolUse hook, event on stdin
  review_gate.py mark <PR URL> <head SHA> claude|codex  record a finished review

A review is recorded as the commit status `review-gate/<reviewer>`, so both agents and
all devices see it, and a new commit starts without one. The merge must name the reviewed
commit, so GitHub refuses it when a newer commit arrives. The gate fails open: when it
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
    r"(^|[/_. -])(o?auth|authn|authz|authenticat[a-z]*|authori[sz][a-z]*|log-?in|sessions?|passwords?|permissions?"
    r"|db|databases?|migrations?|schemas?|sql|payments?|billing|checkout|stripe|invoices?|subscriptions?|refunds?"
    r"|deploy[a-z]*|workflows|dockerfile|compose|terraform|tf|k8s|helm)\d*([/_. -]|$)",
    re.IGNORECASE,
)
WORD_START = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
DOCS = re.compile(r"\.(md|mdx|txt)$", re.IGNORECASE)
VALUE_FLAG = re.compile(r"-[a-zA-Z]*[bFtA]|--(body|body-file|subject|author-email)|\d*(>>?|<)")
FLAGS = r"""["']?\s+(?:-\S+\s+(?:[^-\s]\S*\s+)?)*["']?"""
MERGE = r"\bgh(?:\.exe)?" + FLAGS + "pr" + FLAGS + r"merge\b"
# The only accepted form: an optional `cd <folder>`, then the merge.
PLAIN_MERGE = re.compile(
    r"""\s*(?:(?:cd|Set-Location)\s+("[^"$`]*"|'[^']*'|[^\s;&|"'$`]+)\s*(?:&&|;|\n)\s*)?(""" + MERGE + ".*)",
    re.DOTALL | re.IGNORECASE,
)
# With these, quoted text can run as code.
RUNS_TEXT = re.compile(r"\$\(|`|<<|(?<![\w.])(bash|sh|zsh|eval|iex|invoke-expression|pwsh|powershell|cmd|wsl|ssh|xargs)\b", re.IGNORECASE)
COMMENT = r"(?<![^\s;&|()])#[^\n]*"
QUOTED = re.compile(r"""\\.|(?P<quoted>\$'(?:\\.|[^'\\])*'|'[^']*'|"(?:\\.|[^"\\])*")|(""" + COMMENT + ")", re.DOTALL)
QUOTED_POWERSHELL = re.compile(r"""(?P<quoted>'[^']*'|"[^"]*")|(""" + COMMENT + ")")
UNCLEAR = (
    "Merge stopped: the review gate cannot tell which commit this merges. Run "
    "`gh pr merge <PR URL> --match-head-commit <full head SHA>` as its own command with literal values. "
    "Only `cd <folder> &&` may come before it. If you only mention the command, put that text in a file "
    "with your edit tool and pass the file, for example with `git commit -F` or `--body-file`, or reword it."
)
UNKNOWN = re.compile(r"Could not resolve to|no pull requests found|No commit found|HTTP 404|HTTP 422", re.IGNORECASE)


class Unclear(Exception):
    """The command merges something, but not a pull request we can check up front."""


def gh(*args, cwd=None):
    result = subprocess.run(
        ["gh", *args], cwd=cwd, timeout=8,
        capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
    )
    if result.returncode:
        if UNKNOWN.search(result.stderr):
            raise Unclear(result.stderr.strip())
        raise OSError(result.stderr.strip() or "gh failed")
    return result.stdout


def program_of(word):
    return re.split(r"[/\\]", word)[-1].lower().removesuffix(".exe")


def without_quotes(command, escapes):
    """Drop quoted text. Keep comments, but not their quotes, so an apostrophe there pairs with nothing."""
    def replace(match):
        if match["quoted"]:
            text = match["quoted"].removeprefix("$")[1:-1]
            if program_of(text) == "gh":
                return "gh"
            return "_" if re.search(r"[\s#;&|()]", text) else text  # A quoted single word is still a word.
        return re.sub("[\"']", "", match[0])
    return (QUOTED if escapes else QUOTED_POWERSHELL).sub(replace, command)


def find_merge(command, cwd, escapes=True):
    """Return (selector, repo, sha, cwd) for a plain merge, None without one, and raise Unclear when in doubt."""
    command = command.replace("\r\n", "\n").replace("\\\n" if escapes else "`\n", " ")
    if not re.search(MERGE, command, re.IGNORECASE):
        return None
    plain = PLAIN_MERGE.fullmatch(command)
    if not plain:
        if RUNS_TEXT.search(command) or re.search(MERGE, without_quotes(command, escapes), re.IGNORECASE):
            raise Unclear
        return None  # Only mentioned in quotes.
    if len(re.findall(MERGE, command, re.IGNORECASE)) > 1:
        raise Unclear
    # Quotes are gone after lexing, so a comment would look like arguments.
    if re.search(COMMENT, re.split(r"[;&|\n]", without_quotes(plain[2], escapes))[0]):
        raise Unclear

    lexer = shlex.shlex(plain[2], posix=True, punctuation_chars=";&|()\n")
    lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
    if not escapes:
        lexer.escape = ""
    words = []
    try:
        for word in lexer:
            if word and not word.strip(";&|()\n"):
                break
            words.append(word)
    except ValueError:
        raise Unclear from None
    merge = parse_gh(words[1:])
    if merge and plain[1]:
        cwd = os.path.join(cwd, folder(plain[1].strip("\"'")))
    return (*merge, cwd) if merge else None


def folder(path):
    """Turn the argument of cd into a path that Python understands."""
    if os.name == "nt":
        path = re.sub(r"^/([a-zA-Z])(?=/|$)", r"\1:/", path)
    return os.path.expanduser(path)


def parse_gh(words):
    """Return (selector, repo, sha) when the arguments of gh are a pull request merge."""
    names, repo, sha = [], None, None
    words = iter(words)
    for word in words:
        if word in ("-h", "--help", "--disable-auto"):
            return None
        if word in ("-R", "--repo"):
            repo = next(words, None)
        elif match := re.match(r"(?:--repo=|-R=?)(.+)", word):
            repo = match[1]
        elif word == "--match-head-commit":
            sha = next(words, "")
        elif word.startswith("--match-head-commit="):
            sha = word.partition("=")[2]
        elif VALUE_FLAG.fullmatch(word):
            next(words, None)
        elif not re.match(r"-|\d*[<>]", word):
            names.append(word)
    return (names[2] if len(names) > 2 else None, repo, sha) if names[:2] == ["pr", "merge"] else None


def tool_merge(data, cwd):
    """Return the merge requested through an MCP tool."""
    sha = data.get("expectedHeadSha") or data.get("expected_head_sha")
    if data.get("url"):
        return data["url"], None, sha, cwd
    number = next((data[key] for key in ("number", "pullNumber", "pull_number", "pr_number") if data.get(key)), None)
    repo = next((data[key] for key in ("repository", "repository_full_name", "repo_full_name") if data.get(key)), None)
    if not repo and data.get("repo"):
        repo = f"{data['owner']}/{data['repo']}" if data.get("owner") else data["repo"]
    if not number:
        raise Unclear
    return str(number), repo, sha, cwd


def reviewers_of(repo, sha):
    """Return which of the two agents reviewed exactly this commit."""
    names = gh("api", f"repos/{repo}/commits/{sha}/status?per_page=100",
               "--jq", '.statuses[] | select(.state == "success") | .context')
    return {name for name in ("claude", "codex") if f"review-gate/{name}" in names.split()}


def view(selector, repo=None, cwd=None):
    args = ["pr", "view", *([selector] if selector else []), *(["-R", repo] if repo else [])]
    return json.loads(gh(*args, "--json", "number,url,headRefOid,baseRefName", cwd=cwd))


def check(agent, selector, repo, sha, cwd):
    """Return why this merge must wait, or None when it names a reviewed commit."""
    if repo or "://" in (selector or ""):
        cwd = None
    elif not os.path.isdir(cwd):
        raise Unclear
    if sha is not None and not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Unclear
    pull = view(selector, repo, cwd)
    slug, base = "/".join(pull["url"].split("/")[3:5]), pull["baseRefName"]
    named, sha = sha, sha or pull["headRefOid"]
    files = gh("api", "--paginate", f"repos/{slug}/pulls/{pull['number']}/files?per_page=100",
               "--jq", ".[] | .filename, (.previous_filename // empty)")
    sensitive = [name for name in files.splitlines()
                 if SENSITIVE.search(WORD_START.sub("_", name)) and not DOCS.search(name)]
    done = reviewers_of(slug, sha)
    other = "codex" if agent == "claude" else "claude"
    missing = [name for name in (agent, other) if name not in done] if sensitive else ([] if done else [agent])
    merge = f"`gh pr merge {pull['url']} --match-head-commit {sha}`, plus your usual flags"
    if not missing:
        return None if named else f"Merge stopped: name the reviewed commit. Run {merge}."

    level = "high" if sensitive else "low"
    how = {
        "codex": f"`codex review --base origin/{base}`",
        "claude": f"the code-review skill with `{level} origin/{base}...HEAD`" if agent == "claude"
        else f"`claude -p \"/code-review {level} origin/{base}...HEAD\"`",
    }
    reason = f"Merge stopped: pull request #{pull['number']} has no recorded review of commit {sha}."
    if sensitive:
        reason += f" It touches auth, database, payment or deploy files (such as {sensitive[0]}), so both Claude and Codex must review it."
    return "\n".join([
        reason,
        "1. Check out that commit and run " + " and ".join(how[name] for name in missing) + ".",
        "2. Fix the real findings and push. After a push, review the new commits too and use the new head SHA below.",
        "3. Record each finished review:",
        *(f'   python "$HOME/.claude/hooks/review_gate.py" mark {pull["url"]} {sha} {name}' for name in missing),
        f"4. Merge with {merge}.",
        "Never record a review that did not run, and do not merge another way. Only the user may skip this: "
        "they merge it themselves or create the file ~/.review-gate-off.",
    ])


def hook(agent, event):
    """Return the hook output for a PreToolUse event, or None to stay out of the way."""
    tool, data, cwd = event.get("tool_name", ""), event.get("tool_input") or {}, event.get("cwd") or os.getcwd()
    try:
        if MERGE_TOOL.search(tool):
            merge = tool_merge(data, cwd)
        elif tool in ("Bash", "PowerShell"):
            powershell = tool == "PowerShell" or (os.name == "nt" and agent == "codex")
            merge = find_merge(data.get("command") or "", cwd, escapes=not powershell)
        else:
            return None
        if not merge:
            return None
        reason = None if OFF_SWITCH.exists() else check(agent, *merge)
    except Unclear:
        reason = UNCLEAR
    except Exception as error:
        return {"systemMessage": f"Review gate could not check this merge and let it through: {error}"}
    if OFF_SWITCH.exists():
        return {"systemMessage": f"Review gate is off. Delete {OFF_SWITCH} to turn it on."}
    if not reason:
        return None
    return {"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "deny",
        "permissionDecisionReason": reason,
    }}


def mark(url, sha, reviewer):
    match = re.fullmatch(r"https://github\.com/([^/]+/[^/]+)/pull/\d+", url)
    if not match or not re.fullmatch(r"[0-9a-f]{40}", sha) or reviewer not in ("claude", "codex"):
        sys.exit("Usage: review_gate.py mark <PR URL> <full head SHA> claude|codex")
    try:
        gh("api", f"repos/{match[1]}/statuses/{sha}", "-f", "state=success",
           "-f", f"context=review-gate/{reviewer}", "-f", f"description=Code review finished by {reviewer}")
    except (Unclear, OSError) as error:
        sys.exit(f"Not recorded. The commit must be pushed and you need write access. GitHub says: {error}")
    print(f"Recorded: {reviewer} reviewed {sha}.")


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
