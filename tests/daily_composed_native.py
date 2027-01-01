import json, os, pathlib, re, subprocess as sp, time
r=pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).parent
config=pathlib.Path(os.environ["XDG_CONFIG_HOME"]); (config/"kitty").mkdir(); (config/"zellij").mkdir()
(config/"kitty/kitty.conf").write_text("font_size 15\nbackground #182a52\n")
marker=r/"shell-proof"; first_size=r/"first-pty-size"; shell=r/"test-shell"; shell.write_text("#!/bin/bash\nstty size > "+str(first_size)+"\nprintf \"%s\\n\" \"$PWD\" > "+str(marker)+"\nexec /bin/bash --noprofile --norc\n");shell.chmod(0o700)
(config/"zellij/config.kdl").write_text("default_shell \""+str(shell)+"\"\nshow_startup_tips false\n")
cwd=r/"project";cwd.mkdir(); env=os.environ.copy(); env["SHELL"]=str(shell);env["ZELLIJ_SOCKET_DIR"]=str(r/"zs");pathlib.Path(env["ZELLIJ_SOCKET_DIR"]).mkdir()
script="/tmp/crt-policy/bin/crt-composed-preview.py"
small=os.environ.get("PA_CRT_SMALL_FIXTURE")=="1"
size=(1209,722) if small else (1390,830)
inset=26 if small else 30
aperture=(974,479) if small else (1120,550)
def msg(*args):return json.loads(sp.check_output(["swaymsg","-r",*args]))
def nodes():
    stack=[msg("-t","get_tree")]; out=[]
    while stack:
        n=stack.pop();out.append(n);stack.extend(n.get("nodes",[])+n.get("floating_nodes",[]))
    return out
sentinel=sp.Popen(["kitty","--config","NONE","--class","daily-sentinel","-o","linux_display_server=wayland","/bin/bash","--noprofile","--norc"],env=env,cwd=cwd,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
try:
    for _ in range(70):
        found=[n for n in nodes() if n.get("app_id")=="daily-sentinel"]
        if found:break
        time.sleep(.1)
    assert len(found)==1;time.sleep(.5);orig=[n for n in nodes() if n.get("app_id")=="daily-sentinel"][0];orig_ws=[w["name"] for w in msg("-t","get_workspaces") if w["focused"]][0]
    def run(previous=None):
        argv=["/tmp/crt-policy/bin/post-apollo-crt-terminal"]+(["--reattach",previous] if previous else [])
        logfile=r/("reattach.log" if previous else "launch.log")
        with logfile.open("wb") as log:
            child=sp.Popen(argv,env=env,cwd=cwd,stdout=log,stderr=sp.STDOUT)
            try:
                for _ in range(170):
                    text=logfile.read_text();name=re.search(r"CRT daily session: (post-apollo-crt-[0-9a-f]{16})",text);token=re.search(r"--close ([0-9a-f]{16})",text)
                    if name and token and marker.exists():break
                    if child.poll() is not None:raise AssertionError(text)
                    time.sleep(.12)
                else:raise AssertionError(logfile.read_text())
                session=name.group(1); token=token.group(1); assert not previous or previous==session
                assert marker.read_text().strip()==str(cwd)
                assert [w["name"] for w in msg("-t","get_workspaces") if w["focused"]]==[orig_ws]
                assert not any(w["name"].startswith("crt-daily-") for w in msg("-t","get_workspaces"))
                panes=json.loads(sp.check_output(["/tmp/zellij","--session",session,"action","list-panes","--json"],env=env))
                terminals=[p for p in panes if not p["is_plugin"] and not p["is_suppressed"]]
                assert len(terminals)==1
                assert tuple(map(int,first_size.read_text().split()))==(terminals[0]["pane_content_rows"],terminals[0]["pane_content_columns"])
                ns=nodes();term=[n for n in ns if n.get("app_id")=="post-apollo-crt-daily-"+token];host=[n for n in ns if n.get("name")=="Post Apollo CRT "+token];assert len(term)==len(host)==1
                t,h=term[0],host[0];assert t["focused"] and tuple(t["rect"][k] for k in ("x","y","width","height"))==(h["rect"]["x"]+inset,h["rect"]["y"]+inset,*aperture)
                assert tuple(h["window_rect"][k] for k in ("width","height"))==size
                body=json.loads(sp.check_output(["qs","ipc","--pid",str(h["pid"]),"call","crtPreviewGeometry","aperture",token],env=env)); assert body["controlsClear"] is True,body
                assert (body["apertureWidth"],body["apertureHeight"])==aperture
                assert [n for n in ns if n["id"]==orig["id"]][0]["rect"]==orig["rect"]
                if previous:
                    activation=sp.check_output(["qs","ipc","--pid",str(h["pid"]),"call","crtPreviewGeometry","activate",token],env=env,text=True).strip();assert activation=="false",activation
                    state=json.loads(sp.check_output(["python3","-B",script,"--state",token],env=env));assert state["available"] is False and state["reason"]=="DAILY_CONTROLS_NOT_ADMITTED"
                    result=json.loads(sp.check_output(["python3","-B",script,"--select-tab",token,"1","0"],env=env));assert result["available"] is False and result["reason"]=="DAILY_CONTROLS_NOT_ADMITTED"
                else:
                    for _ in range(80):
                        state=json.loads(sp.check_output(["python3","-B",script,"--state",token],env=env))
                        if state["available"]:break
                        time.sleep(.1)
                    assert state["available"] and len(state["tabs"])==1
                    refused=json.loads(sp.check_output(["python3","-B",script,"--action",token,"close",str(state["active"])],env=env))
                    assert refused["reason"]=="REFUSED"
                sp.run(["python3","-B",script,"--close",token],env=env,check=True); assert child.wait(timeout=12)==0
                assert not any(n.get("app_id")=="post-apollo-crt-daily-"+token for n in nodes())
                assert [w["name"] for w in msg("-t","get_workspaces") if w["focused"]]==[orig_ws]
                out=sp.run(["/tmp/zellij","list-sessions","--no-formatting"],env=env,capture_output=True,text=True);assert out.returncode==0 and session in out.stdout,(out.stdout,out.stderr)
                print(f"COMPOSED DAILY actual {aperture} aperture, host {size}, user-configured shell/cwd, exact close, session survives, previous workspace restored",flush=True)
                return session
            finally:
                if child.poll() is None:child.terminate();child.wait(timeout=12)
    name=run(); stamp=marker.stat().st_mtime_ns;run(name);assert marker.stat().st_mtime_ns==stamp
    print("DAILY_COMPOSED_NATIVE_PASS exact reattach retains running shell",flush=True)
finally:
    sentinel.terminate();sentinel.wait(timeout=5)
