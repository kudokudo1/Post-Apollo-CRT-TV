#!/usr/bin/env python3
"""Explicit disposable preview or opt-in daily CRT; no default-app or compositor config edits."""
import argparse
import json
import importlib.util
import os
from pathlib import Path
import re
import secrets
import shutil
import signal
import socket
import stat
import subprocess
import tempfile
import time

from crt_zellij_control import PrivateZellij, empty
from crt_pretty_kitty import select_kitty, compile_pipeline

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 1390, 830
# Keep an equal 10px safety gutter and preserve the original 100% chassis.
# Percent quantization gives the QML and compositor identical integer geometry.
def fit_chassis(output):
    percent = min(100, (output["width"]-20)*100//WIDTH,
                  (output["height"]-20)*100//HEIGHT)
    if percent < 55:
        raise RuntimeError("This CRT needs a usable output of at least 785x477")
    return (WIDTH*percent+50)//100, (HEIGHT*percent+50)//100, percent

TOKEN = re.compile(r"[0-9a-f]{16}")
RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", "/nonexistent"))
SOCK = os.environ.get("SWAYSOCK")
UID = os.getuid()

def own_dir(p):
    s = p.stat()
    return stat.S_ISDIR(s.st_mode) and s.st_uid == UID

def endpoint(token):
    if not TOKEN.fullmatch(token) or not own_dir(RUNTIME):
        raise RuntimeError("Invalid preview token or runtime directory")
    return RUNTIME / ("pa-crt-preview-" + token + ".sock")

def ipc(*args):
    if not SOCK or not Path(SOCK).is_socket() or Path(SOCK).stat().st_uid != UID:
        raise RuntimeError("No owned Sway IPC socket")
    return json.loads(subprocess.check_output(
        ["swaymsg", "-s", SOCK, "-r", *args], timeout=4))

def command(text):
    result = ipc(text)
    if not isinstance(result,list) or not result or not all(r.get("success") for r in result):
        raise RuntimeError("Sway refused preview geometry")

def workspaces():
    return ipc("-t", "get_workspaces")

def focused():
    rows = [row for row in workspaces() if row.get("focused")]
    if len(rows) != 1: raise RuntimeError("No unique focused workspace")
    return rows[0]

def quoted(value):
    if not isinstance(value,str) or any(ord(c)<32 for c in value):
        raise RuntimeError("Invalid workspace name")
    return '"' + value.replace("\\","\\\\").replace('"','\\"') + '"'

def walk(node, workspace=None):
    if node.get("type") == "workspace": workspace = node.get("name")
    yield node, workspace
    for key in ("nodes","floating_nodes"):
        for child in node.get(key, []): yield from walk(child,workspace)

def exact(child, key, value, workspace, expected_id=None):
    if child.poll() is not None: raise RuntimeError("Preview actor exited")
    candidates = [(n,w) for n,w in walk(ipc("-t","get_tree"))
                  if n.get(key)==value]
    if not candidates: return None
    if len(candidates)!=1: raise RuntimeError("Ambiguous preview actor")
    n,w=candidates[0]
    if (workspace is not None and w!=workspace) or n.get("pid")!=child.pid or (
        expected_id is not None and n.get("id")!=expected_id):
        # Do not relax title/PID/workspace/container identity. A failure
        # reports only the fields necessary to distinguish route from peer.
        expected_pid = child.pid
        observed_pid = n.get("pid")
        mismatch = ("workspace" if workspace is not None and w != workspace else "")
        if observed_pid != expected_pid: mismatch += "+pid" if mismatch else "pid"
        if expected_id is not None and n.get("id") != expected_id:
            mismatch += "+container" if mismatch else "container"
        raise RuntimeError("Preview actor changed native identity: " + json.dumps({
            "mismatch": mismatch, "expected_pid": expected_pid,
            "observed_pid": observed_pid, "expected_workspace": workspace,
            "workspace_matches": w == workspace}, ensure_ascii=True, separators=(",", ":")))
    return n

def wait_actor(child,key,value,workspace):
    until=time.monotonic()+10
    while time.monotonic()<until:
        if focused()["name"]!=workspace:
            raise RuntimeError("Workspace changed during admission")
        node=exact(child,key,value,workspace)
        if node: return node["id"]
        time.sleep(.1)
    raise RuntimeError("Preview actor did not map")

def rect(node, key="rect"):
    r = node.get(key)
    if not isinstance(r, dict) or any(type(r.get(k)) is not int for k in ("x","y","width","height")):
        raise RuntimeError("No exact compositor content geometry")
    return tuple(r[k] for k in ("x","y","width","height"))

def fitted(node, geometry):
    # Sway get_tree pending content is distinct from the client's committed size.
    return (node is not None and node.get("border") == "none"
            and node.get("fullscreen_mode") == 0
            and rect(node) == geometry
            and rect(node, "window_rect") == (0,0,*geometry[2:]))

def place(child,key,value,workspace,ident,geometry):
    x,y,w,h=geometry
    for _ in range(2):
        if focused()["name"]!=workspace:
            raise RuntimeError("Workspace changed during admission")
        if exact(child,key,value,workspace,ident) is None:
            raise RuntimeError("Preview actor unmapped")
        # Float first; no tiled size negotiation can race the later geometry.
        command(f"[con_id={ident}] floating enable, border none")
        time.sleep(.15)
        command(f"[con_id={ident}] resize set width {w} px height {h} px")
        command(f"[con_id={ident}] move absolute position {x} px {y} px")
        until=time.monotonic()+2.5
        stable=None
        while time.monotonic()<until:
            if focused()["name"]!=workspace:
                raise RuntimeError("Workspace changed during admission")
            node=exact(child,key,value,workspace,ident)
            if fitted(node,geometry):
                if stable is None: stable=time.monotonic()
                elif time.monotonic()-stable >= .35: return
            else: stable=None
            time.sleep(.08)
    raise RuntimeError("Compositor did not settle exact preview content geometry")

def aperture(q, child, token, env, home, expected):
    until=time.monotonic()+4
    while time.monotonic()<until:
        if child.poll() is not None: raise RuntimeError("Chassis exited")
        try:
            a=json.loads(subprocess.check_output([q,"ipc","--pid",str(child.pid),
                "call","crtPreviewGeometry","aperture",token],env=env,cwd=home,
                stderr=subprocess.DEVNULL,timeout=1))
            values=[a[k] for k in ("width","height","x","y","apertureWidth","apertureHeight")]
            if any(type(n) is not int for n in values): raise ValueError()
            w,h,x,y,aw,ah=values
            if (w,h)==expected and x>0 and y>0 and aw>0 and ah>0 and x+aw<w and y+ah<h:
                return x,y,aw,ah
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError):
            pass
        time.sleep(.10)
    raise RuntimeError("Chassis did not report the actual configured aperture")

def kitty_size_receipt(state, token, child, expected):
    p=state/"kitty-size.json"
    try:
        if p.is_symlink(): return False
        s=p.stat()
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=UID or s.st_size>1024: return False
        a=json.loads(p.read_text())
        return (a.get("token")==token and a.get("pid")==child.pid
                and type(a.get("width")) is int and type(a.get("height")) is int
                and (a["width"],a["height"])==expected)
    except (OSError,ValueError,AttributeError):
        return False

def pair_settled(qs,term,host_title,app,workspace,host_id,term_id,host_geometry,
                 terminal_geometry,state,token):
    until=time.monotonic()+6
    stable=None
    while time.monotonic()<until:
        if focused()["name"]!=workspace:
            raise RuntimeError("Workspace changed during admission")
        h=exact(qs,"name",host_title,workspace,host_id)
        t=exact(term,"app_id",app,workspace,term_id)
        if fitted(h,host_geometry) and fitted(t,terminal_geometry) and kitty_size_receipt(
                state,token,term,terminal_geometry[2:]):
            if stable is None: stable=time.monotonic()
            elif time.monotonic()-stable>=.9: return True
        else: stable=None
        time.sleep(.10)
    return False


def native_tile_available():
    try:
        result=ipc("stage_director_crt capability")
        return isinstance(result,list) and len(result)==1 and result[0].get("success") is True
    except (OSError,RuntimeError,subprocess.SubprocessError,ValueError):
        return False

def tiled_aperture(w,h):
    percent=max(1,min(100,w*100//WIDTH,h*100//HEIGHT))
    inset=(30*percent+50)//100
    return inset,inset,max(1,w-(210*percent+50)//100-2*inset),max(1,h-(220*percent+50)//100-2*inset)

def tile_parent(host_id,term_id):
    found=[]
    for n,w in walk(ipc("-t","get_tree")):
        children=n.get("nodes",[])
        if n.get("type")=="con" and len(children)==2 and [c.get("id") for c in children]==[host_id,term_id]:
            if not n.get("floating_nodes"):found.append((n,w))
    return found[0] if len(found)==1 else (None,None)

def wait_tiled_host(qs,title,workspace,host_id):
    until=time.monotonic()+6
    while time.monotonic()<until:
        n=exact(qs,"name",title,workspace,host_id)
        if n:
            x,y,w,h=rect(n)
            if w>80 and h>80 and fitted(n,(x,y,w,h)):
                return (x,y,w,h)
        time.sleep(.10)
    raise RuntimeError("CRT tiled host did not settle")

def native_pair_settled(q,qs,term,title,app,workspace,host_id,term_id,state,token,env,home):
    until=time.monotonic()+12
    stable=None;previous=None
    while time.monotonic()<until:
        host=exact(qs,"name",title,workspace,host_id)
        guest=exact(term,"app_id",app,workspace,term_id)
        group,w=tile_parent(host_id,term_id)
        if host and guest and group and w==workspace:
            x,y,hw,hh=rect(host);ax,ay,aw,ah=tiled_aperture(hw,hh)
            hg=(x,y,hw,hh);tg=(x+ax,y+ay,aw,ah)
            if (rect(group)==hg and fitted(host,hg) and fitted(guest,tg)
                    and kitty_size_receipt(state,token,term,(aw,ah))):
                if previous!=(hg,tg):previous=(hg,tg);stable=time.monotonic()
                elif stable is not None and time.monotonic()-stable>.9:
                    if aperture(q,qs,token,env,home,(hw,hh))==(ax,ay,aw,ah):
                        return hg,tg
            else:stable=None;previous=None
        time.sleep(.10)
    raise RuntimeError("Native CRT tile/aperture did not settle exact content")

def stop_child(child):
    if child is None or child.poll() is not None: return
    child.terminate()
    try: child.wait(timeout=3)
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait(timeout=3)

def request_preview(token, request):
    path=endpoint(token)
    s=path.lstat()
    if not stat.S_ISSOCK(s.st_mode) or s.st_uid!=UID:
        raise RuntimeError("Not an owned preview close endpoint")
    with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as conn:
        conn.settimeout(8 if request!=b"close\n" else 3)
        conn.connect(str(path)); conn.sendall(request)
        result=bytearray()
        while b"\n" not in result:
            piece=conn.recv(4096)
            if not piece: break
            result.extend(piece)
            if len(result)>32768: raise RuntimeError("Oversized preview response")
        return bytes(result)

def close_preview(token):
    if request_preview(token,b"close\n")!=b"ok\n":
        raise RuntimeError("Preview close refused")

def control_preview(token,target=None,expected=None,action=None):
    req=(f"rename {expected} ".encode("ascii")+json.dumps(action[1],ensure_ascii=False).encode("utf-8")+b"\n" if isinstance(action,tuple) else f"action {action} {expected}\n".encode("ascii") if action else b"state\n" if target is None else f"select {target} {expected}\n".encode("ascii"))
    try:
        reply=json.loads(request_preview(token,req))
        if reply.get("kind")!="crt-zellij-state": raise ValueError()
        allowed={"kind","version","available","reason","session","tabs","active","panes","fullscreen","sync","floating"}
        if set(reply)!=allowed or any(not isinstance(t,dict) or set(t)!={"id","number"} for t in reply["tabs"]):
            raise ValueError()
        return reply
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RuntimeError):
        return empty()

def launch(daily=False, reattach=None, *, kitty_binary=None, pretty_root=None, shader_disabled=False, shader_required=False):
    daily_policy=None
    if daily:
        spec=importlib.util.spec_from_file_location("crt_daily_policy",ROOT/"bin/crt-daily-policy.py")
        daily_policy=importlib.util.module_from_spec(spec); spec.loader.exec_module(daily_policy)
        launch_cwd=Path.cwd()
    elif reattach is not None:
        raise RuntimeError("Reattach requires daily mode")
    # No import/use of live terminal state, shell histories, or existing session
    # names. The only window metadata consulted is Sway geometry/identity.
    if not os.environ.get("WAYLAND_DISPLAY"):
        raise RuntimeError("Run from a Wayland Sway/SwayPX session")
    prior=focused()
    output=prior["rect"]
    native_tile=daily and native_tile_available()
    fitted_width, fitted_height, percent = fit_chassis(output)
    if daily:print("CRT native tiled layout" if native_tile else "CRT fixed floating compatibility layout",flush=True)
    token=secrets.token_hex(8)
    name,again=daily_policy.daily_session(token,reattach) if daily else ("crt-"+token,False)
    workspace=prior["name"] if daily else "crt-preview-"+token
    if not daily and any(w["name"]==workspace for w in workspaces()):
        raise RuntimeError("Preview workspace already exists")
    path=endpoint(token)
    state=Path(tempfile.mkdtemp(prefix="pa-crt-preview-"))
    home=state/"home"; zsock=state/"zs"
    for p in (home,zsock,home/"config",home/"data",home/"cache"):
        p.mkdir(mode=0o700)
    env=os.environ.copy()
    for key in list(env):
        if key.startswith("ZELLIJ") or key in ("KITTY_LISTEN_ON","KITTY_WINDOW_ID","KITTY_PID","QS_CONFIG_PATH","QS_CONFIG_NAME","XDG_ACTIVATION_TOKEN","DESKTOP_STARTUP_ID"):
            env.pop(key,None)
    marker=state/"kitty-size-pending"
    marker.touch(mode=0o600,exist_ok=False)
    env.update(PA_CRT_PREVIEW_SCRIPT=str(Path(__file__).resolve()),PA_CRT_GEOMETRY_STATE=str(state),HOME=str(home),XDG_CONFIG_HOME=str(home/"config"),
               XDG_DATA_HOME=str(home/"data"),XDG_CACHE_HOME=str(home/"cache"),
               ZELLIJ_SOCKET_DIR=str(zsock),PA_CRT_PILOT_TOKEN=token,
               SHELL="/usr/bin/bash",HISTFILE="/dev/null")
    q=shutil.which("qs"); zellij=shutil.which("zellij")
    if not all((q,zellij)): raise RuntimeError("Quickshell and Zellij required")
    kitty,pretty_args,shader_status=select_kitty(os.environ,env,binary=kitty_binary,
        pretty_root=pretty_root,disabled=shader_disabled,required=shader_required)
    if shader_required and not compile_pipeline(kitty,pretty_args,env):
        raise RuntimeError("Pretty Kitty required, but the selected runtime could not compile its pipeline")
    print(shader_status,flush=True)
    if len(str(path).encode())>=100 or len(str(zsock).encode())>=70:
        raise RuntimeError("Preview socket paths too long")
    qs=term=None
    env["PA_CRT_DAILY"]="1" if daily else "0"
    env["PA_CRT_DAILY_NATIVE_BINDING"]="1" if daily else "0"
    env["PA_CRT_FIT_PERCENT"]=str(percent)
    # Match the native chassis size hints to the already computed viewport
    # before its first map. Neither resize nor exact admission is relaxed.
    env["PA_CRT_FIXED_APERTURE"]="0" if native_tile else "1"
    env["PA_CRT_NATIVE_TILE"]="1" if native_tile else "0"
    if daily:
        terminal_env=daily_policy.daily_environment(os.environ,token,state)
        print("CRT daily requested session: "+name,flush=True)
    control=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    control.bind(str(path)); os.chmod(path,0o600); control.listen(1); control.settimeout(.25)
    inode=path.lstat().st_ino
    try:
        if not daily:
            command("workspace "+quoted(workspace))
        if focused()["name"]!=workspace: raise RuntimeError("New workspace not focused")
        with (state/"chassis.log").open("wb") as qlog, (state/"kitty.log").open("wb") as klog:
            qs=subprocess.Popen([q,"--no-color","-p",str(ROOT/"ComposedChassis.qml")],
                env=env,cwd=home,stdout=qlog,stderr=subprocess.STDOUT,start_new_session=True)
            host_title=("Post Apollo CRT " if daily else "Post-Apollo CRT Pilot ")+token
            host_id=wait_actor(qs,"name",host_title,workspace)
            if focused()["name"]!=workspace: raise RuntimeError("Preview workspace changed")
            # Re-read the new workspace: a changed output must not inherit
            # stale coordinates from the origin workspace.
            current=focused()["rect"]
            if current!=output:
                raise RuntimeError("Usable output changed during CRT admission")
            if native_tile:
                command(f"[con_id={host_id}] floating disable, border none")
                hg=wait_tiled_host(qs,host_title,workspace,host_id)
                x,y,_,_=hg
            else:
                x=output["x"]+(output["width"]-fitted_width)//2
                y=output["y"]+(output["height"]-fitted_height)//2
                hg=(x,y,fitted_width,fitted_height)
                place(qs,"name",host_title,workspace,host_id,hg)
            ax,ay,aw,ah=aperture(q,qs,token,env,home,hg[2:])
            tg=(x+ax,y+ay,aw,ah)
            # Give Kitty the aperture size before mapping. Actual placement is
            # still owned and verified by the compositor; this avoids a stale
            # full-output preferred client size during tiled startup.
            if daily:
                app="post-apollo-crt-daily-"+token
                argv=daily_policy.terminal_argv(kitty,zellij,token,name,again,aw,ah,
                    str(ROOT/"bin/crt-kitty-size-watch.py"),pretty_args)
                # GUI terminal output is never retained by this supervisor.
                term=subprocess.Popen(argv,env=terminal_env,cwd=launch_cwd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True)
            else:
                app="post-apollo-crt-preview-"+token
                term=subprocess.Popen([kitty,"--config","NONE","--single-instance=no",
                    "--class",app,"--title","CRT Preview "+token,
                    "-o","linux_display_server=wayland","-o","remember_window_size=no",
                    "-o",f"initial_window_width={aw}","-o",f"initial_window_height={ah}",
                    "-o","resize_in_steps=no","-o","hide_window_decorations=yes",
                    "-o",f"watcher={ROOT/'bin/crt-kitty-size-watch.py'}",
                    *pretty_args,zellij,"--session",name],
                    env=env,cwd=home,stdout=klog,stderr=subprocess.STDOUT,start_new_session=True)
            term_id=wait_actor(term,"app_id",app,workspace)
            if native_tile:
                command(f"stage_director_crt pair {token} {host_id} {term_id} {qs.pid} {term.pid}")
                hg,tg=native_pair_settled(q,qs,term,host_title,app,workspace,host_id,term_id,state,token,env,home)
                aw,ah=tg[2:]
                print("CRT native tile admitted; one ordinary layout unit.",flush=True)
            else:
                for attempt in range(2):
                    place(term,"app_id",app,workspace,term_id,tg)
                    command(f"[con_id={term_id}] focus")
                    if pair_settled(qs,term,host_title,app,workspace,host_id,term_id,hg,tg,state,token):
                        break
                else:
                    raise RuntimeError("CRT pair did not settle: compositor or Kitty actual content disagrees")
            if daily:
                # The real Zellij process must see the *final* Kitty PTY size
                # on startup, not the first compositor-wide tiled configure.
                ready=state/"kitty-aperture-admitted"
                tmp=state/"kitty-aperture-ready.tmp"
                with tmp.open("x") as f:
                    os.fchmod(f.fileno(),0o600)
                    f.write(token)
                os.replace(tmp,ready)
            marker.unlink()
            print(f"CRT aperture verified: {aw}x{ah} logical pixels; actual Kitty size receipt agrees.",flush=True)
            print("CRT daily session: "+name+"; close detaches without killing session." if daily else "CRT preview only. Independent windows; do not drag or resize yet.",flush=True)
            if daily and not native_tile: print("Independent windows: do not drag or resize yet; ordinary launcher unchanged.",flush=True)
            print(f"Close either preview window, Ctrl+C in the launch terminal, or run:\n  python3 {__file__} --close {token}",flush=True)
            if not daily: print(f"Private preview home retained on exit: {home}",flush=True)
            # One bounded state/selection owner for the existing private session.
            # The QML preview requests only while its controls are visible; no
            # recurring compositor geometry polling or background writes.
            zowner=None
            if daily:
                try:
                    until=time.monotonic()+5
                    while time.monotonic()<until:
                        try:
                            if zowner is None:
                                zowner=PrivateZellij(zellij,name,terminal_env,launch_cwd,state,term,daily=True)
                            if zowner.state()["available"]:break
                        except (OSError,ValueError,RuntimeError): pass
                        time.sleep(.1)
                    else:zowner=None
                except (OSError,ValueError,RuntimeError):zowner=None
                print("Daily chassis controls "+("admitted for exact native terminal client." if zowner else "unavailable; use terminal keyboard."),flush=True)
            else:
                zowner=PrivateZellij(zellij,name,env,home,state,term)
            if zowner:
                try:
                    subprocess.check_output([q,"ipc","--pid",str(qs.pid),"call",
                        "crtPreviewGeometry","activate",token],env=env,cwd=home,
                        stderr=subprocess.DEVNULL,timeout=2)
                except (OSError,subprocess.SubprocessError):
                    print("CRT controls unavailable; terminal still owns input.",flush=True)
            while qs.poll() is None and term.poll() is None:
                try: conn,_=control.accept()
                except socket.timeout: continue
                with conn:
                    try:
                        conn.settimeout(.5)
                        req=bytearray()
                        while b"\n" not in req and len(req)<192:
                            part=conn.recv(192-len(req))
                            if not part:break
                            req.extend(part)
                        if req==b"close\n":
                            conn.sendall(b"ok\n")
                            break
                        if req==b"state\n":
                            result=zowner.state() if zowner else empty("DAILY_CONTROLS_NOT_ADMITTED")
                        else:
                            match=re.fullmatch(rb"select ([0-9]{1,10}) ([0-9]{1,10})\n",req)
                            operation=re.fullmatch(rb"action (new|arm-close|close|full|float|sync|frame|pin) ([0-9]{1,10})\n",req)
                            rename=re.fullmatch(rb"rename ([0-9]{1,10}) (.+)\n",req)
                            if rename and zowner:
                                result=zowner.rename(int(rename[1]),json.loads(rename[2]))
                            elif operation and zowner:
                                result=zowner.operate(operation[1].decode(),int(operation[2]))
                            else:
                                result=(zowner.select(int(match[1]),int(match[2])) if match and zowner else empty("DAILY_CONTROLS_NOT_ADMITTED" if daily else "REFUSED"))
                            # Deliberate exact dial selection returns keyboard
                            # focus to its own Kitty only on this workspace.
                            if ((match or operation or rename) and result.get("available") and result.get("reason") in ("READY","ACKNOWLEDGED")
                                    and (not match or result.get("active")==int(match[1]))
                                    and ((native_tile and tile_parent(host_id,term_id)[1]==focused()["name"]
                                          and exact(qs,"name",host_title,None,host_id) is not None
                                          and exact(term,"app_id",app,None,term_id) is not None)
                                         or (not native_tile and focused()["name"]==workspace
                                             and exact(term,"app_id",app,workspace,term_id) is not None))):
                                command(f"[con_id={term_id}] focus")
                        conn.sendall(json.dumps(result,separators=(",",":")).encode("ascii")+b"\n")
                    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                        # A disconnected/slow local requester must not close
                        # the separately owned native terminal.
                        continue
    finally:
        # Exact subprocess handles, and only the newly named session in its
        # isolated socket namespace. Never pkill or attach to a daily session.
        if term is not None and not daily:
            try: subprocess.run([zellij,"kill-session",name],env=env,cwd=home,
                stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3)
            except (OSError,subprocess.TimeoutExpired): pass
        stop_child(term); stop_child(qs)
        marker.unlink(missing_ok=True)
        control.close()
        if path.is_socket() and path.lstat().st_ino==inode: path.unlink()
        try:
            if not daily and focused()["name"]==workspace:
                command("workspace "+quoted(prior["name"]))
        except (OSError,RuntimeError,subprocess.SubprocessError): pass
        print(f"Daily CRT closed; session {name} retained; ordinary launcher unchanged." if daily else f"Preview closed; original launcher unchanged. Scratch: {state}",flush=True)

def check_pretty_kitty(kitty_binary=None,pretty_root=None):
    # Same runtime/pipeline selection as actual launch, with a disposable
    # compiler cache and no Sway or Zellij session.
    with tempfile.TemporaryDirectory(prefix="pa-crt-shader-check-") as d:
        r=Path(d)
        env=os.environ.copy()
        for key,name in (("HOME","home"),("XDG_CONFIG_HOME","config"),
                         ("XDG_DATA_HOME","data"),("XDG_CACHE_HOME","cache")):
            p=r/name;p.mkdir(mode=0o700);env[key]=str(p)
        try:
            binary,options,status=select_kitty(os.environ,env,binary=kitty_binary,
                pretty_root=pretty_root,required=True)
        except RuntimeError as e:
            print(str(e),flush=True);return 2
        if not compile_pipeline(binary,options,env):
            print("Pretty Kitty option accepted, but its offline shader compile did not verify.",flush=True)
            return 2
        print("Pretty Kitty pipeline parsed and compiled by the selected Kitty runtime; GPU display still unverified.",flush=True)
        return 0

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group()
    modes.add_argument("--close",metavar="TOKEN")
    modes.add_argument("--state",metavar="TOKEN")
    modes.add_argument("--select-tab",nargs=3,metavar=("TOKEN","TAB_ID","EXPECTED_ACTIVE_ID"))
    modes.add_argument("--action",nargs=3,metavar=("TOKEN","ACTION","EXPECTED_ACTIVE_ID"))
    modes.add_argument("--rename-tab",nargs=3,metavar=("TOKEN","EXPECTED_ACTIVE_ID","NAME"))
    modes.add_argument("--daily",action="store_true",help="opt-in normal-user terminal; original launcher unchanged")
    modes.add_argument("--check-pretty-kitty",action="store_true",help="offline native pipeline compile; do not open a window")
    parser.add_argument("--reattach",metavar="CRT_SESSION",help="reattach exact existing daily CRT session")
    parser.add_argument("--kitty-binary",metavar="ABSOLUTE_PATH",help="explicit existing Kitty executable; no installation")
    parser.add_argument("--pretty-kitty-root",metavar="ABSOLUTE_PATH",help="existing Pretty Kitty checkout or Kitty config root")
    shader=parser.add_mutually_exclusive_group()
    shader.add_argument("--no-pretty-kitty",action="store_true",help="keep original terminal settings without forcing Pretty Kitty")
    shader.add_argument("--require-pretty-kitty",action="store_true",help="refuse launch if Pretty Kitty is unavailable")
    args=parser.parse_args()
    if args.reattach and not args.daily: parser.error("--reattach requires --daily")
    if args.check_pretty_kitty:
        if args.no_pretty_kitty: parser.error("--check-pretty-kitty cannot disable Pretty Kitty")
        return check_pretty_kitty(args.kitty_binary,args.pretty_kitty_root)
    if args.close: close_preview(args.close)
    elif args.state: print(json.dumps(control_preview(args.state)))
    elif args.rename_tab:
        token,expected,name=args.rename_tab
        if not expected.isdecimal() or len(expected)>10 or len(name.encode("utf-8"))>48:
            print(json.dumps(empty("REFUSED")))
        else: print(json.dumps(control_preview(token,expected=int(expected),action=("rename",name))))
    elif args.action:
        token,action,expected=args.action
        if action not in ("new","arm-close","close","full","float","sync","frame","pin") or not expected.isdecimal() or len(expected)>10:
            print(json.dumps(empty("REFUSED")))
        else: print(json.dumps(control_preview(token,expected=int(expected),action=action)))
    elif args.select_tab:
        token,target,expected=args.select_tab
        if not target.isdecimal() or not expected.isdecimal() or len(target)>10 or len(expected)>10:
            print(json.dumps(empty("REFUSED")))
        else:
            print(json.dumps(control_preview(token,int(target),int(expected))))
    else:
        def interrupted(_sig, _frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, interrupted)
        try: launch(args.daily,args.reattach,kitty_binary=args.kitty_binary,
            pretty_root=args.pretty_kitty_root,shader_disabled=args.no_pretty_kitty,
            shader_required=args.require_pretty_kitty)
        except KeyboardInterrupt: pass
    return 0

if __name__=="__main__":
    raise SystemExit(main())
