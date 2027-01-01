#!/usr/bin/env python3
"""Private native XDG size-admission regression; no live Wayland/IPC socket."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import resource
import secrets
import shutil
import subprocess as sp
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("sway", type=Path)
parser.add_argument("--render-device", default="")
parser.add_argument("--legacy-qml", type=Path, help="optional exact pre-fix QML for comparative trace")
args = parser.parse_args()
assert os.environ.get("PA_CRT_PRIVATE") == "HEADLESS_ONLY"
assert not any(os.environ.get(k) for k in ("SWAYSOCK", "WAYLAND_DISPLAY", "DISPLAY"))
assert args.sway.is_absolute() and args.sway.is_file()
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
qs = shutil.which("qs")
swaymsg = shutil.which("swaymsg")
assert qs and swaymsg

def stop(p):
    if p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=8)
        except sp.TimeoutExpired:
            p.kill()
            p.wait(timeout=5)

def wait_for(fn, seconds=8):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        value = fn()
        if value is not None:
            return value
        time.sleep(.08)
    raise AssertionError("Private native geometry did not settle")

def test(output_width, output_height):
    with tempfile.TemporaryDirectory(prefix="pa-crt-admission-") as tmp:
        root = Path(tmp)
        rt = root / "runtime"
        home = root / "home"
        for p in (rt, home, root/"config", root/"data", root/"cache"):
            p.mkdir(mode=0o700)
        env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": str(home), "XDG_RUNTIME_DIR": str(rt),
            "XDG_CONFIG_HOME": str(root/"config"), "XDG_DATA_HOME": str(root/"data"),
            "XDG_CACHE_HOME": str(root/"cache"), "LANG": "C.UTF-8",
            "TMPDIR": str(root),
            "DBUS_SESSION_BUS_ADDRESS": "unix:path="+str(root/"no-session-bus"),
            "DBUS_SYSTEM_BUS_ADDRESS": "unix:path="+str(root/"no-system-bus"),
            "PIPEWIRE_RUNTIME_DIR": str(rt), "PIPEWIRE_REMOTE":"no-pipewire",
            "WLR_BACKENDS": "headless", "WLR_HEADLESS_OUTPUTS":"1",
            "WLR_LIBINPUT_NO_DEVICES":"1", "WLR_RENDERER_ALLOW_SOFTWARE":"1",
        }
        if args.render_device:
            env["WLR_RENDER_DRM_DEVICE"] = args.render_device
        if os.environ.get("LD_LIBRARY_PATH"):
            env["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH"]
        config=root/"sway.conf"
        config.write_text(
            f"xwayland disable\noutput * mode {output_width}x{output_height}\n"
            "focus_follows_mouse no\ndefault_border pixel 2px\n"
            "default_floating_border pixel 4px\n")
        with (root/"sway.log").open("wb") as slog:
            compositor=sp.Popen([str(args.sway),"-c",str(config)],env=env,cwd=home,
                                 stdout=slog,stderr=sp.STDOUT,start_new_session=True)
            try:
                def socket_pair():
                    assert compositor.poll() is None, (root/"sway.log").read_text()
                    sockets=list(rt.glob("sway-ipc.*.sock"))
                    displays=[p for p in rt.glob("wayland-*") if p.is_socket()]
                    if len(sockets)==len(displays)==1 and str(compositor.pid) in sockets[0].name:
                        return sockets[0], displays[0]
                sock,display=wait_for(socket_pair)
                env.update(SWAYSOCK=str(sock),WAYLAND_DISPLAY=display.name)
                def msg(*argv):
                    return json.loads(sp.check_output([swaymsg,"-s",str(sock),"-r",*argv],
                                                      env=env,cwd=home,timeout=4))
                def walk(node):
                    yield node
                    for key in ("nodes","floating_nodes"):
                        for child in node.get(key,[]):
                            yield from walk(child)
                def find(pid,title):
                    rows=[n for n in walk(msg("-t","get_tree"))
                          if n.get("pid")==pid and n.get("name")==title]
                    assert len(rows)<=1
                    return rows[0] if rows else None
                # Use the real supervisor's exact admission/readback, not a
                # test-only resize implementation. It can address only our
                # freshly verified private socket.
                sys.path.insert(0,str(ROOT/"bin"))
                spec=importlib.util.spec_from_file_location("crt_supervisor",ROOT/"bin/crt-composed-preview.py")
                owner=importlib.util.module_from_spec(spec)
                spec.loader.exec_module(owner)
                owner.SOCK=str(sock)
                owner.RUNTIME=rt
                out=wait_for(lambda: next((x for x in msg("-t","get_outputs")
                    if x["rect"]["width"]==output_width and x["rect"]["height"]==output_height),None))
                assert out["rect"]["x"]==out["rect"]["y"]==0
                target_width,target_height,percent=owner.fit_chassis(out["rect"])
                center=((output_width-target_width)//2,(output_height-target_height)//2,
                        target_width,target_height)
                modes=[("supervised",ROOT/"ComposedChassis.qml",True),
                       ("standalone",ROOT/"ComposedChassis.qml",False)]
                if args.legacy_qml:
                    modes.insert(0,("exact-legacy",args.legacy_qml,False))
                for name,qml,locked in modes:
                    token=secrets.token_hex(8)
                    title="Post Apollo CRT "+token
                    workspace="crt-native-"+name
                    assert all(x.get("success") for x in msg("workspace "+workspace))
                    child_env=dict(env,PA_CRT_DAILY="1",PA_CRT_PILOT_TOKEN=token,
                                   PA_CRT_FIT_PERCENT=str(percent),WAYLAND_DEBUG="client")
                    if locked:
                        child_env["PA_CRT_FIXED_APERTURE"]="1"
                    trace=root/(name+".log")
                    with trace.open("wb") as qlog:
                        child=sp.Popen([qs,"--no-color","-p",str(qml)],env=child_env,cwd=home,
                                       stdout=qlog,stderr=sp.STDOUT,start_new_session=True)
                        try:
                            row=wait_for(lambda: find(child.pid,title))
                            # No placement command has been sent for this actor.
                            print("CRT_FIRST_NATIVE_MAP",name,output_width,output_height,
                                  row["type"],row["window_rect"],flush=True)
                            if locked:
                                assert row["type"]=="floating_con",row["type"]
                                assert (row["window_rect"]["width"],row["window_rect"]["height"])==(target_width,target_height)
                            else:
                                assert row["type"]=="con",row["type"]
                            def actual_size():
                                try:
                                    a=json.loads(sp.check_output([qs,"ipc","--pid",str(child.pid),
                                        "call","crtPreviewGeometry","aperture",token],env=child_env,
                                        timeout=1,stderr=sp.DEVNULL))
                                    return (a["width"],a["height"])
                                except (OSError,ValueError,sp.SubprocessError,KeyError):
                                    return None
                            if locked:
                                owner.place(child,"name",title,workspace,row["id"],center)
                                assert wait_for(lambda: True if actual_size()==center[2:] else None)
                            elif name=="standalone":
                                # The unsupervised visual fixture remains
                                # resizable. Let its ordinary tiled map settle
                                # before a deliberate standalone float/resize.
                                wait_for(lambda: True if actual_size()==(
                                    output_width-4,output_height-4) else None)
                                time.sleep(.45)
                                alt=(80,70,target_width-120,target_height-80)
                                owner.place(child,"name",title,workspace,row["id"],alt)
                                assert wait_for(lambda: True if actual_size()==alt[2:] else None)
                                print("CRT_STANDALONE_RESIZE_PASS",alt[2:],flush=True)
                        finally:
                            stop(child)
                    # Only protocol geometry from this synthetic client is
                    # reported; no unrelated Wayland/title or user data.
                    shapes=[]
                    for line in trace.read_text(errors="replace").splitlines():
                        m=re.search(r"xdg_toplevel[@#]\d+\.(set_min_size|set_max_size|configure)\((\d+),\s*(\d+)",line)
                        if m:
                            item=(m[1],int(m[2]),int(m[3]))
                            if not shapes or shapes[-1]!=item:
                                shapes.append(item)
                    print("CRT_NATIVE_XDG_CONFIGURES",name,(output_width,output_height),shapes,flush=True)
                    assert shapes,"native xdg trace missing"
                    if locked:
                        assert ("set_min_size",target_width,target_height) in shapes
                        assert ("set_max_size",target_width,target_height) in shapes
                        wrong=[x for x in shapes if x[0]=="configure" and x[1]>0
                               and x[2]>0 and x[1:]!=(target_width,target_height)]
                        assert not wrong,wrong
                    else:
                        assert ("set_min_size",target_width,target_height) not in shapes
                        assert ("set_max_size",target_width,target_height) not in shapes
            finally:
                stop(compositor)

for width,height in ((1360,768),(2560,1440)):
    test(width,height)
print("CRT_CHASSIS_NATIVE_ADMISSION_PASS")
