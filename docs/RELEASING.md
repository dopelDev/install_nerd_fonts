# Releasing install-nerd-fonts

A release is prepared with git alone and published by hand on the two hosting sites, so no
API token is ever needed:

| Steps | What | Who |
| --- | --- | --- |
| 1–7 | Branch, version, CHANGELOG, checks, commit, tag, merge, push `main` and the tag to Gitea and GitHub, notes to the clipboard | The maintainer, or a coding agent with git over SSH |
| 8 | Publish the release pages on Gitea and on GitHub | The maintainer, in the browser |

The remotes are `gitea` (the Gitea instance, where CI runs) and `origin` (GitHub).

## Before you start

- Clean working tree, on `main`, up to date with both remotes; CI is green on `main`.
- Pick the version with [Semantic Versioning](https://semver.org/): patch (`0.3.1`) for
  fixes, minor (`0.4.0`) for new commands, options or visible behaviour, major for
  incompatible changes to the CLI (options, exit codes, supported Python versions).

```bash
V=0.3.1      # new version
PREV=0.3.0   # previous version
git switch main && git pull --ff-only origin main
git log --oneline v$PREV..main     # what goes into the release
```

## 1. Release branch

```bash
git switch -c release/v$V main
```

## 2. Version and CHANGELOG

- `src/nerd_fonts/_version.py`: `__version__ = "X.Y.Z"`. It is the only place that holds
  the version; `pyproject.toml` reads it from there.
- `CHANGELOG.md`: a new `## [X.Y.Z] - YYYY-MM-DD` section above the previous one, with
  Added, Changed, Removed, Fixed or Security as needed, and the link at the end of the
  file: `[X.Y.Z]: https://github.com/dopelDev/install_nerd_fonts/releases/tag/vX.Y.Z`.

A test fails when the version in the code has no CHANGELOG section.

## 3. Checks

```bash
make ci                          # ruff, then pytest with coverage; reinstalls the package
.venv/bin/nerd-fonts version     # expected: install-nerd-fonts X.Y.Z (...)
make release-notes V=$V          # expected: the notes of the new section
```

When the release changes what the CLI shows, regenerate the README images first with
`make screenshots` (see the README).

## 4. Commit and tag

```bash
git add src/nerd_fonts/_version.py CHANGELOG.md
git commit -m "Release $V"
git tag -a v$V -m "install-nerd-fonts $V" -m "One-line summary. See CHANGELOG.md for the full notes."
git show --stat v$V              # expected: the tag, the commit and its files
```

Optional: push the branch to Gitea first to see CI pass before anything is public:
`git push -u gitea release/v$V`.

## 5. Fast-forward `main`

```bash
git switch main
git merge --ff-only release/v$V  # expected: "Fast-forward"
git branch -d release/v$V        # add `git push gitea --delete release/v$V` if you pushed it
```

## 6. Push `main`, then the tag

```bash
git push gitea main && git push origin main
git push gitea v$V && git push origin v$V      # expected: * [new tag]  vX.Y.Z -> vX.Y.Z
git ls-remote --tags origin v$V               # expected: refs/tags/vX.Y.Z and ^{} on your commit
```

The pushes start CI on Gitea for `main` and for the tag; wait until both pass. Once the tag
is on GitHub it is public: do not move or reuse it.

## 7. Notes to the clipboard

```bash
make release-notes V=$V | xclip -selection clipboard   # X11; wl-copy on Wayland, pbcopy on macOS
```

## 8. Publish (by hand)

On both sites choose the tag `vX.Y.Z`, use `vX.Y.Z` as the title and paste the notes:

- Gitea: `<your Gitea URL>/<owner>/install_nerd_fonts/releases/new`, then Publish (not a
  draft, not a pre-release).
- GitHub: <https://github.com/dopelDev/install_nerd_fonts/releases/new>, tick "Set as the
  latest release", then Publish.

Optional assets: `.venv/bin/pip install build && .venv/bin/python -m build`, then attach the
files of `dist/` to both releases.

## If something goes wrong

- Before the tag is pushed: fix it with normal commits (`git revert` on `main`), never with a
  force push.
- A published release with a problem: delete the release page, then the tag
  (`git push gitea --delete v$V`, `git push origin --delete v$V`, `git tag -d v$V`). Clones
  that already fetched the tag keep it, so prefer publishing a new patch version over reusing
  the same tag.
