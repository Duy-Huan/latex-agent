# AGENTS.md

Rules for agents developing this repository. See `CLAUDE.md` for commands and architecture.

## Git workflow

- **Worktree branches stay local.** Commit in the worktree and never push that branch to GitHub.
- **`dev` is the integration branch.** Work from every worktree is merged into `dev`, and `dev` is pushed.
- **`main` only takes `dev`**, through a `dev` -> `main` pull request, once all CI checks pass. Never commit or push to `main` directly.
- Merging into `main` publishes a release (see below), so merge only when the user asks.
