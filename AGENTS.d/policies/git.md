## Git policy

This policy supplements AGENTS.md for Git work in every mode and every workflow.
It does not grant permissions: a command still has to be allowed by the enabled
mode, and staging, commits and pushes keep the confirmations AGENTS.md asks for.

### Reading

- Reading the repository needs no confirmation in any mode: `status`, `log`,
  `show`, `diff`, `blame`, `branch` listing (`--list`, `-a`, `-v`,
  `--merged`), `tag --list`, `remote -v`, `rev-parse`, `ls-files`,
  `stash list` and `worktree list`.
- `git fetch` contacts the remote: it follows AGENTS.md's external-access
  rules. Without `--prune` it changes no branch.

### Creating or destroying branches: always ask

- Ask before every command that creates, deletes, renames or moves a branch,
  local or remote. This applies in every mode, inside a confirmed workflow and
  with agent_mode enabled.
- In the question, name the branch, the commit it starts from or points to, and
  whether it exists on a remote.
- Commands that create a branch:
  - `git branch <name>`, `git checkout -b`, `git switch -c`;
  - `git worktree add -b`;
  - `git push` that creates a new branch on a remote, including `-u` for a
    branch the remote does not have.
- Commands that destroy a branch:
  - `git branch -d` and `-D`;
  - `git push <remote> --delete <branch>` and `git push <remote> :<branch>`;
  - `git fetch --prune` and `git remote prune`, which delete remote-tracking
    branches;
  - `git worktree remove` together with its branch.
- Commands that rename or move a branch, which destroy its old name or position:
  - `git branch -m` and `-M`, `git branch -f`;
  - `git checkout -B`, `git switch -C`;
  - `git update-ref` or `git reset` on another branch's ref (`refs/heads/...`).
- One confirmation covers one branch operation as stated. A different name,
  starting point or remote needs a new confirmation; do not batch branches.
- Before deleting, say whether the branch is merged into its upstream or the
  default branch. Never force-delete (`-D`) a branch with unmerged commits
  without listing the commits that would be lost.
- Never delete, rename or move the default branch or a protected branch.
- If the user's request already names the exact branch operation ("create
  branch fix/login from main"), restate it and ask once to confirm before
  running it.

### Switching branches

- Switching to an existing branch (`git switch <branch>`,
  `git checkout <branch>`) creates nothing and needs no extra confirmation
  beyond the enabled mode.
- With uncommitted changes, stop and ask instead of stashing, discarding or
  carrying them to the other branch.

### Commits: always through CreateCommit

- Every commit the agent creates goes through the CreateCommit workflow
  (AGENTS.d/workflows/CreateCommit.md): its review, staging, canonical message
  and safety rules. Never run `git commit -m`, or any other commit, outside it.
- Any request to commit, whatever its wording ("commit this", "save it in a
  commit"), is a request for CreateCommit. Restate the workflow and what it will
  stage, and ask once: that confirmation covers the workflow and the commit.
- This applies in every mode, in approved plans, inside other workflows and
  with agent_mode enabled. A plan or workflow that needs a commit runs
  CreateCommit for it.
- Other commands that create commits (`merge` with a merge commit, `revert`,
  `cherry-pick`, `am`, `commit --amend`, `rebase`) are history operations: ask
  first, as AGENTS.md requires, and say that they bypass CreateCommit. When the
  command can stop before committing (`merge --no-commit`, `revert --no-commit`,
  `cherry-pick --no-commit`), prefer that and finish with CreateCommit.
- If AGENTS.d/workflows/CreateCommit.md is missing, do not commit: say so and ask
  the user to restore it. Commit in another format only when the user's message
  explicitly asks for that one commit.

### History and publishing

- Staging, pushes, rebases, resets, tags and history rewrites follow AGENTS.md:
  the rules of the enabled mode and its outward-facing actions. A push that
  creates or deletes a remote branch is also a branch operation above.
