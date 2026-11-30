#!/usr/bin/env bash
# selftest.sh — assert that a provisioned LanEx appliance is actually usable.
#
# Runs INSIDE the appliance, as root, after provision.sh. Three callers, one
# implementation on purpose:
#
#   * .github/workflows/windows-installer.yml, job `provision-e2e` — the only
#     proof CI has that provisioning works at all (it cannot run WSL).
#   * the same workflow's `bake-rootfs` job, before exporting the tarball, so a
#     broken appliance can never become a published release asset.
#   * a maintainer, by hand: `wsl -d lanex -u root -- bash selftest.sh`.
#
# provision.sh's own verify() is the subset of this that a user-facing installer
# can act on (it feeds Setup's Retry dialog). This file is the maintainer's
# version: it checks everything, keeps going after a failure so one run reports
# every problem, and says which ones failed.
#
# The Docker daemon check needs a running daemon: provision.sh never starts
# it, so provision-e2e starts dockerd by hand first (the stand-in for the
# distro's first systemd boot).
#
# LANEX_BAKE=1 (the bake-rootfs job, same switch provision.sh reads) checks a
# shared template rather than one user's appliance, so two checks flip:
#   * the identity marker must be ABSENT: Setup writes it per install, and a
#     template that carried one would give every user the same identity;
#   * the daemon is not checked: the bake container has no systemd and no
#     privileges, and the daemon starting on first boot is provision-e2e's job.
# Before this switch every tag's bake failed on exactly these two checks.
set -u

BAKE="${LANEX_BAKE:-0}"
APP_USER="${LANEX_USER:-lanex}"
ENGINE="docker"
if [ -f "${LANEX_SETUP_CHOICES:-}" ] && command -v python3 >/dev/null 2>&1; then
    ENGINE="$(python3 -c \
        'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8")); print(d.get("choices", d).get("engine", "docker"))' \
        "$LANEX_SETUP_CHOICES")" || ENGINE="invalid"
fi
pass=0
fail=0

ok()   { printf 'PASS  %s\n' "$1"; pass=$((pass+1)); }
bad()  { printf 'FAIL  %s\n' "$1"; fail=$((fail+1)); }
check() {  # check <label> <shell command...>
    local label="$1"; shift
    if eval "$*" >/dev/null 2>&1; then ok "$label"; else bad "$label"; fi
}

printf '== LanEx appliance self-test (user: %s)\n' "$APP_USER"

check "appliance user exists"          "id -u '$APP_USER'"
check "/etc/sudoers.d/lanex is valid"  "visudo -cqf /etc/sudoers.d/lanex"
# The bug this catches: the sudoers write silently failing, which made LanEx's
# own installer die minutes later inside apt with an unrelated message.
check "passwordless sudo works"        "runuser -l '$APP_USER' -c 'sudo -n true'"
check "wsl.conf: systemd = true"       "grep -Eq '^systemd *= *true' /etc/wsl.conf"
check "wsl.conf: default = $APP_USER"  "grep -Eq '^default *= *$APP_USER' /etc/wsl.conf"
check "wsl.conf: interop enabled"      "grep -Eq '^enabled *= *true' /etc/wsl.conf"
if [ "$BAKE" = "1" ]; then
    check "baked template carries no install identity" "test ! -e /etc/lanex/appliance.json"
else
    check "appliance identity marker"  "grep -q '\"installId\"' /etc/lanex/appliance.json"
fi
case "$ENGINE" in
    docker)
        check "docker is installed"            "command -v docker"
        check "$APP_USER is in the docker group" "id -nG '$APP_USER' | grep -qw docker"
        if [ "$BAKE" = "1" ]; then
            printf 'SKIP  the docker daemon answers (baked template: no systemd until first boot)\n'
        else
            check "the docker daemon answers"  "timeout 60 docker info >/dev/null 2>&1"
        fi
        ;;
    podman) check "podman is installed" "command -v podman" ;;
    none) ok "engine: none (minimal profile)" ;;
    *) bad "saved container-engine choice is valid" ;;
esac
# Both preconditions the appliance's "you never need a terminal" promise rests
# on. The home dir is where the launcher's `cd ~` puts the server and where new
# designs land; apt-get is what the Tools tab installs native tools with.
# Without either, the cockpit hands the user a shell command instead.
check "$APP_USER can write in its home" \
    "runuser -l '$APP_USER' -c 'touch ~/.lanex-selftest && rm -f ~/.lanex-selftest'"
check "apt-get is available for tool installs" "command -v apt-get"
check "lanex --help"                   "runuser -l '$APP_USER' -c 'lanex --help'"
check "lanex --version"                "runuser -l '$APP_USER' -c 'lanex --version'"
locked_versions() {
    # The single-quoted script is intentionally expanded by the target login
    # shell, not this root self-test process.
    # shellcheck disable=SC2016
    runuser -l "$APP_USER" -c '
        launcher=$(readlink -f "$(command -v lanex)")
        py=$(sed -n "1s/^#!//p" "$launcher")
        "$py" -c '\''import importlib.metadata as m; assert m.version("librelane") == "3.0.4"; assert m.version("ciel") == "2.6.1"'\''
    '
}
if locked_versions >/dev/null 2>&1; then
    ok "locked librelane 3.0.4 + ciel 2.6.1"
else
    bad "locked librelane 3.0.4 + ciel 2.6.1"
fi
if [ -n "${LANEX_BUILD_MANIFEST:-}" ] || [ -n "${LANEX_SETUP_CHOICES:-}" ]; then
    if [ -f "${LANEX_BUILD_MANIFEST:-}" ] && [ -f "${LANEX_SETUP_CHOICES:-}" ] &&
       runuser -u "$APP_USER" -- env HOME="/home/${APP_USER}" USER="$APP_USER" \
         LOGNAME="$APP_USER" PATH="/usr/local/bin:/usr/bin:/bin:/home/${APP_USER}/.local/bin" \
         lanex --setup-check "$LANEX_BUILD_MANIFEST" --setup-choices "$LANEX_SETUP_CHOICES"; then
        ok "all selected components pass strict readiness"
    else
        bad "all selected components pass strict readiness"
    fi
else
    printf 'SKIP  selected components (base-image test; finalization requires systemd/Docker)\n'
fi
# The distro's own first-run screen must never appear: `wsl --import` normally
# skips OOBE, but the appliance promise is "no prompt, ever".
if [ -f /etc/wsl-distribution.conf ]; then
    check "distro OOBE disabled"       "! grep -Eq '^[[:space:]]*command[[:space:]]*=' /etc/wsl-distribution.conf"
fi

printf -- '-- lanex --version: %s\n' \
    "$(runuser -l "$APP_USER" -c 'lanex --version' 2>&1 | tail -1)"
printf '== %d passed, %d failed\n' "$pass" "$fail"
[ "$fail" -eq 0 ]
