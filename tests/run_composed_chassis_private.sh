#!/bin/bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
run=$(mktemp -d /var/tmp/pa-crt-pilot.XXXXXXXX)
zellij="${ZELLIJ_FIXTURE_BINARY:-$HOME/.local/bin/zellij}"
test -x "$zellij"
# Bind only system files, exact source and disposable state; no host HOME,
# user session bus, audio socket, network or input devices.
bwrap --unshare-net --unshare-pid --die-with-parent --ro-bind /usr /usr --ro-bind /etc /etc --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --symlink usr/sbin /sbin --proc /proc --dev /dev --tmpfs /tmp --tmpfs /run --ro-bind "$root" /tmp/crt-source --bind "$run" "$run" --ro-bind "$zellij" /tmp/zellij bash -c '
set -euo pipefail
run=$1
export HOME="$run/home" XDG_RUNTIME_DIR="$run/runtime" XDG_CONFIG_HOME="$run/home/config" XDG_DATA_HOME="$run/home/data" XDG_CACHE_HOME="$run/home/cache"
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
chmod 700 "$XDG_RUNTIME_DIR"
cd "$HOME"
export DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/no-bus DBUS_SYSTEM_BUS_ADDRESS=unix:path=/tmp/no-sysbus PIPEWIRE_RUNTIME_DIR=/tmp PIPEWIRE_REMOTE=no-pipewire
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 WLR_HEADLESS_OUTPUTS=1
export LIBGL_ALWAYS_SOFTWARE=1
unset WAYLAND_DISPLAY SWAYSOCK DISPLAY ZELLIJ ZELLIJ_SESSION_NAME ZELLIJ_PANE_ID
export PA_CRT_PRIVATE=HEADLESS_ONLY PA_CRT_PILOT_TOKEN=local-only
printf "xwayland disable\noutput HEADLESS-1 mode --custom 1600x1100\n" >"$run/sway.conf"
/usr/bin/sway -c "$run/sway.conf" >"$run/sway.log" 2>&1 & p=$!
trap "kill $p 2>/dev/null || true" EXIT
for ((i=0;i<100;i++)); do [[ -S "$XDG_RUNTIME_DIR/wayland-1" ]] && break; sleep .05; done
export WAYLAND_DISPLAY=wayland-1
[[ -S "$XDG_RUNTIME_DIR/$WAYLAND_DISPLAY" ]]
qs --no-color -p /tmp/crt-source/ComposedChassis.qml >"$run/qs.log" 2>&1 & q=$!
trap "kill $q $p 2>/dev/null || true" EXIT
kitty --config NONE --class "post-apollo-crt-fixture-$PA_CRT_PILOT_TOKEN" --title "CRT synthetic only" -o linux_display_server=wayland /tmp/zellij --session crt-synthetic >"$run/kitty.log" 2>&1 & k=$!
trap "kill $k $q $p 2>/dev/null || true" EXIT
python3 -B /tmp/crt-source/tests/composed_chassis_native.py
' native "$run"
printf 'Private proof artifacts: %s\n' "$run"
