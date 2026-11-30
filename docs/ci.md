# CI/CD

What runs on GitHub, when, and what a red mark means. The workflows live in
`.github/workflows/`; their helper scripts in `scripts/ci/`.

## When things run

| Event | CI | Differential | Windows installer | CodeQL |
|---|---|---|---|---|
| Push to `dev` | yes | yes | build + checks | yes |
| Push to `main` | yes | yes | build + checks | yes |
| Pull request | yes | into `main` only | build + checks | yes |
| Tag `v*` | | | build + bake + candidate | |
| Schedule (on `main`) | daily 06:00 UTC | daily 07:30 UTC | Mondays: full release rehearsal | Sundays |
| Manual (Actions tab) | yes | yes | candidate, optional publish | yes |

A newer push to the same branch or pull request cancels the run in flight,
except on `main`, where every commit keeps a finished result.

`dependency-watch.yml` runs on the 3rd of each month and opens an issue when a
pinned download (Ubuntu rootfs, PDK files, Python wheels, the LibreLane image)
is missing or changed. Dependabot opens one grouped pull request into `dev`
each month for the Actions versions and the CI tool pins.

## CI (`ci.yml`)

The gate for every change. Its last job, **CI result**, is green only when all
the others are, and its summary has one row per job saying what it protects.
If you turn on branch protection, require that one check.

| Job | Proves |
|---|---|
| Lint | Workflows parse and their scripts pass shellcheck (actionlint); workflow security (zizmor, below); no Python syntax errors or undefined names (ruff); shell scripts pass shellcheck and are LF; every JS module parses; no emoji in the UI. |
| Tests | pytest on Python 3.10-3.13. 3.11+ install the exact package versions users get (`windows/setup/constraints.txt`); 3.10 the newest that fit, because that is what `install.sh` falls back to there. |
| Frontend | The display functions against golden fixtures (Node 24). |
| Package | The wheel carries every asset, installs clean, and `lanex --version` matches `pyproject.toml`. The wheel is kept as an artifact for 14 days. |
| GTKWave handoff | A real simulation opened in real GTKWave shows exactly what was simulated. |
| Lifecycle | `install.sh` install, start, doctor and uninstall on Ubuntu 24.04 and macOS 15. |
| RTL->GDS | The SPM example to GDS on sky130 in the LibreLane image. |
| Forward compatibility | Advisory, never red: the newest librelane pre-release and Python 3.14. A problem shows as a yellow warning. |

## CodeQL (`codeql.yml`)

GitHub's security scanner over the Python server, the browser UI, the Go
launcher and the workflows (the test suite and vendored files are left out).
Findings land in the Security tab under Code scanning. On a pull request
GitHub adds a "CodeQL" check that fails when the change brings in a new high
or critical alert: fix it, or dismiss it there with a reason if it is a false
positive.

## Differential (`differential.yml`)

The same design through four flow paths with hard equivalence gates, and the
live API end to end. Slower (10-20 minutes), so pull requests get it only when
they target `main`. See `scripts/ci/README.md`.

## Windows installer (`windows-installer.yml`)

Builds `LanEx.exe` and `LanEx-Setup.exe`, lints and provisions the appliance
in a container twice (first install and Repair), and checks the Ubuntu rootfs
pin. GitHub runners cannot run WSL 2, so the real install is tested by hand on
VMs; a green run means the pieces build and their logic is right.

On a `v*` tag it also bakes the appliance rootfs and assembles a verified
candidate bundle (artifact `LanEx-Windows-candidate-...`). Every Monday the
same bake and gate run on `main` as a rehearsal, so a broken release path shows
up days before a tag instead of on it.

Publishing stays manual: run the workflow from the Actions tab with
`publish_release` on, a new `release_tag`, and the path of the VM acceptance
evidence. It refuses unless CI and Differential both passed on that commit.

Each candidate carries signed build provenance, so anyone can check that a
`LanEx-Setup.exe` was built by this workflow from a given commit, with no
code-signing certificate involved:

```
gh attestation verify LanEx-Setup.exe -R lanex-eda/lanex
```

## Workflow security

- Every action is pinned to a full commit SHA, with its version in a comment.
  Dependabot moves the pins; nobody edits them by hand.
- Workflows get read-only tokens by default; a job that needs more (the
  publish job, the provenance step, CodeQL) asks for exactly that.
- `actions/checkout` never leaves the token in `.git/config`.
- No `${{ }}` expression is pasted into a script; values reach scripts as
  environment variables, so a crafted branch name or input cannot run code.
- No dependency cache in the workflow that builds release binaries.
- zizmor (in the Lint job) enforces all of the above on every change, and
  checks online that each pinned SHA is a real commit of that action.

## When a run is red

- **Start with the summary.** Open the run's Summary tab: CI result lists
  every job, and the test job's table names each failing test and what it
  protects.
- **"Not acquired by a runner", or a job cancelled that nobody cancelled.**
  GitHub had no machine free (macOS arm64 runners run short at times).
  Nothing is wrong with the code: use *Re-run failed jobs*.
- **Differential or the live API job.** Their logs are attached to the run
  as an artifact (`differential-evidence`, `api-e2e-logs`) whenever they
  fail: the server log, each run's `flow.log`, the project's queue.
- **Never** turn a check off or mark it allowed-to-fail to get a green run.
  A check that is wrong gets fixed; a flaky test gets its cause fixed.

## Releasing

1. Set `[project] version` in `pyproject.toml` to the release version and
   stamp the tag into the Unix installers
   (`python scripts/stamp_release_ref.py v<version>`).
2. Commit, then tag that commit `v<version>`. The tag run refuses a tag that
   does not match the version the app reports (`scripts/ci/release_version.py`).
3. Test the candidate bundle on the VMs, then publish as above.

## Running the checks locally

```
python -m pip install -r scripts/ci/requirements-lint.txt
actionlint
zizmor .github/workflows
ruff check --select E9,F63,F7,F82 lanex scripts windows
python -m pytest lanex/tests -q
node lanex/tests/frontend_test.mjs
```

On Windows, run pytest with `PYTHONUTF8=1`; some tests only pass on Linux.
