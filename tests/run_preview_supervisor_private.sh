#!/bin/bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
run=$(mktemp -d /var/tmp/pa-crt-preview-native.XXXXXXXX)
zellij="$HOME/.local/bin/zellij"; cp "$root/tests/preview_supervisor_native.py" "$run/check.py"
bwrap --unshare-net --unshare-pid --die-with-parent --ro-bind /usr /usr --ro-bind /etc /etc --symlink usr/lib /lib --symlink usr/lib64 /lib64 --symlink usr/bin /bin --symlink usr/sbin /sbin --proc /proc --dev /dev --tmpfs /tmp --tmpfs /run --ro-bind "$root" /tmp/crt-source --bind "$run" "$run" --ro-bind "$zellij" /tmp/zellij bash -c '
set -euo pipefail
run=$1
export HOME="$run/home" XDG_RUNTIME_DIR="$run/runtime" XDG_CONFIG_HOME="$run/home/config" XDG_DATA_HOME="$run/home/data" XDG_CACHE_HOME="$run/home/cache"
mkdir -p "$HOME" "$XDG_RUNTIME_DIR" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_CACHE_HOME"
chmod 700 "$XDG_RUNTIME_DIR"; cd "$HOME"; export PATH=/tmp:/usr/bin
export DBUS_SESSION_BUS_ADDRESS=unix:path=/tmp/no-bus DBUS_SYSTEM_BUS_ADDRESS=unix:path=/tmp/no-sysbus PIPEWIRE_RUNTIME_DIR=/tmp PIPEWIRE_REMOTE=no-pipewire
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 WLR_HEADLESS_OUTPUTS=1 LIBGL_ALWAYS_SOFTWARE=1
unset WAYLAND_DISPLAY SWAYSOCK DISPLAY ZELLIJ ZELLIJ_SESSION_NAME ZELLIJ_PANE_ID
printf "xwayland disable\noutput HEADLESS-1 mode --custom 1600x1100\n" >"$run/sway.conf"
/usr/bin/sway -c "$run/sway.conf" >"$run/sway.log" 2>&1 & p=$!
trap "kill $p 2>/dev/null || true" EXIT
for ((i=0;i<100;i++)); do [[ -S "$XDG_RUNTIME_DIR/wayland-1" ]] && break; sleep .05; done
export WAYLAND_DISPLAY=wayland-1 SWAYSOCK=$(printf "%s\n" "$XDG_RUNTIME_DIR"/sway-ipc.*.sock)
kitty --config NONE --class crt-unrelated-synthetic --title crt-unrelated-synthetic -o linux_display_server=wayland /bin/bash --noprofile --norc >"$run/sentinel.log" 2>&1 & k=$!
trap "kill $k $p 2>/dev/null || true" EXIT
python3 -B "$run/check.py"
' native "$run"
