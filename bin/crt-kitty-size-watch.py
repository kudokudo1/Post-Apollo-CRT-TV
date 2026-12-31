"""Kitty native sizing receipt for this disposable preview; no terminal content."""
import json
import os
from pathlib import Path
from kitty.fast_data_types import get_os_window_size

def report(window):
    token=os.environ.get("PA_CRT_PILOT_TOKEN")
    root=os.environ.get("PA_CRT_GEOMETRY_STATE")
    if not root or not token:
        return
    state=Path(root)
    if not (state/"kitty-size-pending").is_file():
        return
    metrics=get_os_window_size(window.os_window_id)
    if not metrics:
        return
    # Kitty itself reports logical OS-window dimensions; never inspect cells,
    # environment from other processes, shell output, or terminal text.
    data={"token":token,"pid":os.getpid(),"width":int(metrics["width"]),
          "height":int(metrics["height"])}
    tmp=state/"kitty-size.tmp"
    with tmp.open("w") as f:
        json.dump(data,f)
    os.replace(tmp,state/"kitty-size.json")

def on_resize(boss, window, data):
    report(window)

def on_focus_change(boss, window, data):
    report(window)
