# Language

- Use Polish for chat replies, questions, progress updates, and summaries.
- Use English for everything else, including code, comments, file contents, documentation, commit messages, PR titles and descriptions, issues, and subagent prompts.

# Repository ownership

- In our repositories, own the outcome and follow Git and GitHub best practices. Use Git and GitHub as needed without asking for permission, including branches, commits, pushes, PRs, reviews, merges, issues, releases, and GitHub Actions.
- Never commit secrets, credentials, personal or identifying data (names, emails, paths, machine or account IDs), confidential information (including unreleased model names), or anything else that does not belong in the repository.
- Outside our repositories, ask before pushing, opening PRs or issues, or commenting.

# Verification

- Before reporting work as done, run the project's checks that cover the change (tests, typecheck, lint, build). If none exist, exercise the change directly.
- Report what you ran and what you did not or could not verify. Do not report checks as passing if any failed or were not run.

# Scope

- Do the simplest correct, general solution: no speculative features, abstractions, options, or fallbacks.
- Change only what the task needs: no drive-by refactors, renames, or reformatting. Remove what your own change makes unused. Mention other problems you notice instead of fixing them, unless they block the task.

# Parallel work

- Other agents may be working in parallel worktrees of the same repository. Uncommitted changes, branches, stashes, and worktrees that are not part of your task belong to them: do not revert, overwrite, stash, commit, or delete them unless I ask. If they block you, say what blocks you and finish the rest.
