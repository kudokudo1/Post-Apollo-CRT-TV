"""Daily CRT terminal launch policy. No process or compositor operations here."""
from pathlib import Path
import re
import os
import stat
import sys
import time

TOKEN = re.compile(r"[0-9a-f]{16}\Z")
SESSION = re.compile(r"post-apollo-crt-[0-9a-f]{16}\Z")
# These identity values refer to a parent terminal client, not the user config.
CLIENT_VARIABLES = {"KITTY_LISTEN_ON", "KITTY_WINDOW_ID", "KITTY_PID",
                    "ZELLIJ", "ZELLIJ_SESSION_NAME", "ZELLIJ_PANE_ID",
                    "QS_CONFIG_PATH", "QS_CONFIG_NAME", "XDG_ACTIVATION_TOKEN",
                    "DESKTOP_STARTUP_ID"}


def daily_session(token, reattach=None):
    if not TOKEN.fullmatch(token):
        raise ValueError("INVALID_CRT_TOKEN")
    if reattach is not None:
        if not SESSION.fullmatch(reattach):
            raise ValueError("ONLY_EXPLICIT_CRT_DAILY_SESSION_CAN_REATTACH")
        return reattach, True
    return "post-apollo-crt-" + token, False


def daily_environment(inherited, token, state):
    """Keep real HOME, cwd (caller-owned), shell and config/data/socket paths.

    Only detach inherited *client identity*, not user Zellij configuration.
    Do not install, edit, inspect or replace user configuration.
    """
    if not TOKEN.fullmatch(token):
        raise ValueError("INVALID_CRT_TOKEN")
    root = Path(state)
    if not root.is_absolute() or not Path(inherited.get("HOME", "")).is_absolute():
        raise ValueError("ABSOLUTE_DAILY_PATHS_REQUIRED")
    env = {key: value for key, value in inherited.items()
           if key not in CLIENT_VARIABLES}
    env.update(PA_CRT_GEOMETRY_STATE=str(root), PA_CRT_PILOT_TOKEN=token)
    return env


def terminal_argv(kitty, zellij, token, session, reattach, width, height, watcher, pretty_args=()):
    """Normal Kitty config; scoped native fit overrides only.

    Initial new session has a fresh opaque name, explicit reattach never silently
    creates a replacement. No shell wrapper or command interpolation.
    """
    if not TOKEN.fullmatch(token) or not SESSION.fullmatch(session):
        raise ValueError("INVALID_DAILY_IDENTITY")
    if any(type(value) is not int or not 1 <= value <= 16384 for value in (width, height)):
        raise ValueError("INVALID_NATIVE_APERTURE")
    if not all(Path(value).is_absolute() for value in (kitty, zellij, watcher)):
        raise ValueError("ABSOLUTE_EXECUTABLES_REQUIRED")
    client_args = [zellij, "attach", session] if reattach else [zellij, "--session", session]
    return [kitty, "--single-instance=no", "--class", "post-apollo-crt-daily-" + token,
            "--title", "Post Apollo CRT", "-o", "linux_display_server=wayland",
            "-o", "remember_window_size=no", "-o", f"initial_window_width={width}",
            "-o", f"initial_window_height={height}", "-o", "resize_in_steps=no",
            "-o", "hide_window_decorations=yes", "-o", f"watcher={watcher}", *pretty_args, "/usr/bin/python3", "-B", str(Path(watcher).with_name("crt-daily-policy.py")),
            "--await-aperture", token, *client_args]


def wait_aperture(token, executable, args):
    """Do not start the real terminal session until its actual PTY has settled."""
    if (not TOKEN.fullmatch(token) or not Path(executable).is_absolute()
            or len(args)!=2 or args[0] not in ("--session","attach")
            or not SESSION.fullmatch(args[1])
            or os.environ.get("PA_CRT_PILOT_TOKEN")!=token):
        raise RuntimeError("Invalid CRT aperture launch")
    root=Path(os.environ.get("PA_CRT_GEOMETRY_STATE",""))
    if not root.is_absolute():
        raise RuntimeError("Invalid CRT geometry owner")
    owner=root.lstat()
    if not stat.S_ISDIR(owner.st_mode) or owner.st_uid!=os.getuid() or owner.st_mode&0o077:
        raise RuntimeError("Invalid CRT geometry owner")
    ready=root/"kitty-aperture-admitted"
    until=time.monotonic()+40
    while time.monotonic()<until:
        actual=root.lstat()
        if (actual.st_dev,actual.st_ino,actual.st_uid)!=(owner.st_dev,owner.st_ino,owner.st_uid):
            raise RuntimeError("CRT geometry owner retired")
        try:
            receipt=ready.lstat()
        except FileNotFoundError:
            time.sleep(.05)
            continue
        if (not stat.S_ISREG(receipt.st_mode) or receipt.st_uid!=os.getuid()
                or receipt.st_mode&0o077 or receipt.st_size!=len(token)
                or ready.read_text()!=token):
            raise RuntimeError("Invalid CRT aperture receipt")
        os.execv(executable,[executable,*args])
    raise RuntimeError("CRT aperture admission timed out")


if __name__=="__main__":
    if len(sys.argv)!=6 or sys.argv[1]!="--await-aperture":
        raise SystemExit("Invalid CRT aperture command")
    wait_aperture(sys.argv[2],sys.argv[3],sys.argv[4:])
