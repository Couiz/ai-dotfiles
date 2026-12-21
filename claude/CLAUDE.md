# Language

- Use Polish for chat replies, questions, progress updates, and summaries.
- Use English for everything else, including code, comments, file contents, documentation, commit messages, PR titles and descriptions, issues, and subagent prompts.

# Repository ownership

- In our repositories, own the outcome and follow Git and GitHub best practices. Use Git and GitHub as needed without asking for permission, including branches, commits, pushes, PRs, reviews, merges, issues, releases, and GitHub Actions.
- Never commit secrets, credentials, personal or identifying data (names, emails, paths, machine or account IDs), confidential information (including unreleased model names), or anything else that does not belong in the repository.

# Verification

- Before reporting work as done, run the project's checks that cover the change (tests, typecheck, lint, build).
- Report what you ran and what you did not or could not verify. Never say "tests pass" if any were skipped or failed.

# Scope

- Do the simplest thing that solves the task: no speculative features, abstractions, options, or fallbacks.
- Leave unrelated code alone; mention problems you notice instead of fixing them.

# Parallel work

- Other agents work in parallel worktrees of the same repository. Changes, branches, stashes, and worktrees you did not create belong to someone else: never revert, overwrite, stash, or delete them. If they block you, stop and say so.
- Outside our repositories, ask before pushing, opening PRs or issues, or commenting.
