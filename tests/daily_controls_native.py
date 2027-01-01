"""Native private SwayPX, Kitty and Zellij pointer/keyboard integration."""
import os, tempfile, pathlib, subprocess as sp, time, json, re, signal, shutil, socket, struct, ctypes, array
from pathlib import Path
import argparse
import resource
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description="Private native daily CRT control witness")
parser.add_argument("--sway",type=Path,required=True)
parser.add_argument("--kitty",type=Path,required=True)
parser.add_argument("--zellij",type=Path,required=True)
parser.add_argument("--pretty-root",type=Path,required=True)
parser.add_argument("--render-device",required=True)
parser.add_argument("--artifacts",type=Path,required=True)
parser.add_argument("--output",choices=("dp","hdmi"),default="hdmi")
parser.add_argument("--extra-client",action="store_true",help="Verify exact second-client refusal and original peer recovery")
args=parser.parse_args()
assert os.environ.get("PA_CRT_PRIVATE")=="HEADLESS_ONLY"
assert not any(os.environ.get(k) for k in ("SWAYSOCK","WAYLAND_DISPLAY","DISPLAY"))
assert all(p.is_absolute() and p.is_file() for p in (args.sway,args.kitty,args.zellij))
assert args.pretty_root.is_absolute() and args.pretty_root.is_dir()
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
d=args.artifacts.resolve();d.mkdir(mode=0o700)
(d/"company-stage").mkdir(mode=0o700)
crt=ROOT
sway=args.sway;kitty=args.kitty;zellij=args.zellij;shader=args.pretty_root
launcher=crt/"bin/post-apollo-crt-terminal"
(d/"screen-grid.py").write_text("import os,sys,time\nfrom pathlib import Path\np=Path(sys.argv[1]).parent/'tty-size'\np.with_name('tty-first').write_text(str(os.get_terminal_size()))\nwhile True:\n    w,h=os.get_terminal_size()\n    p.write_text(f'{w}x{h}')\n    text='\\x1b[2J\\x1b[H'\n    for r in range(1,h+1):\n        text+=f'\\x1b[{r};1H'+''.join(str((c//10)%10) if c%10==0 else str(c%10) for c in range(1,w+1))\n    sys.stdout.write(text);sys.stdout.flush();time.sleep(0.8)\n")
def test(label,w,h):
 with tempfile.TemporaryDirectory(prefix="pa-crt-",dir="/dev/shm") as run:
  r=Path(run);home=r/"h";rt=r/"r";config=home/"config";data=home/"data";cache=home/"cache";zs=r/"zs"
  for p in [home,rt,config,data,cache,zs,config/"kitty",config/"zellij"]:p.mkdir(mode=0o700)
  project=home/"project";project.mkdir()
  marker=r/"shell-proof";shell=r/"test-shell"
  shell.write_text(f"#!/bin/bash\nprintf %s \"$PWD\" > {marker}\nexec /usr/bin/python3 {d}/screen-grid.py {marker}\n");shell.chmod(0o700)
  (config/"kitty/kitty.conf").write_text("font_size 11\nfont_family family=\"GohuFont 11 Nerd Font Mono\"\nbackground #1B0623\n")
  (config/"zellij/config.kdl").write_text(f"default_shell \"{shell}\"\nshow_startup_tips false\n")
  env={"HOME":str(home),"XDG_RUNTIME_DIR":str(rt),"XDG_CONFIG_HOME":str(config),"XDG_DATA_HOME":str(data),"XDG_CACHE_HOME":str(cache),"PATH":str(zellij.parent)+":/usr/bin","USER":os.environ.get("USER","test"),"LOGNAME":os.environ.get("USER","test"),"SHELL":str(shell),"HISTFILE":"/dev/null","TMPDIR":"/dev/shm","LANG":"C.UTF-8","ZELLIJ_SOCKET_DIR":str(zs),"DBUS_SESSION_BUS_ADDRESS":f"unix:path={r}/no-bus","DBUS_SYSTEM_BUS_ADDRESS":f"unix:path={r}/no-system-bus","PIPEWIRE_RUNTIME_DIR":str(r),"PIPEWIRE_REMOTE":"no-pipewire","XDG_CURRENT_DESKTOP":"sway","XDG_SESSION_TYPE":"wayland","LD_LIBRARY_PATH":os.environ.get("LD_LIBRARY_PATH",""),"WLR_BACKENDS":"headless","WLR_HEADLESS_OUTPUTS":"2","WLR_LIBINPUT_NO_DEVICES":"1","WLR_RENDER_DRM_DEVICE":args.render_device,"WLR_RENDERER_FORCE_SOFTWARE":"1","WLR_RENDERER_ALLOW_SOFTWARE":"1","LIBGL_ALWAYS_SOFTWARE":"1","EGL_PLATFORM":"surfaceless"}
  conf=r/"config";conf.write_text(f"xwayland disable\noutput HEADLESS-1 mode 2560x1440 position 0,0\noutput HEADLESS-2 mode 1360x768 position 2560,0\nworkspace 1 output HEADLESS-1\nworkspace XX output HEADLESS-2\nfocus_follows_mouse no\nanimation_duration_ms 250\nanimation open CRT\nanimation close CRT\ndefault_border pixel 2px\ndefault_floating_border pixel 4px\n")
  log=d/"company-stage"/f"crt-{label}-sway.log";slog=log.open("wb")
  senv=dict(env)
  for key in ("WLR_RENDERER_FORCE_SOFTWARE","LIBGL_ALWAYS_SOFTWARE","EGL_PLATFORM"):senv.pop(key,None)
  p=sp.Popen([str(sway),"-c",str(conf)],env=senv,cwd=home,stdout=slog,stderr=sp.STDOUT,start_new_session=True)
  child=None;private_session=None
  try:
   for _ in range(100):
    socks=list(rt.glob("sway-ipc.*.sock"));ways=[q for q in rt.glob("wayland-*") if q.is_socket()]
    if len(socks)==len(ways)==1:break
    if p.poll() is not None:raise RuntimeError(log.read_text())
    time.sleep(.05)
   assert len(socks)==len(ways)==1 and socks[0].is_socket()
   assert str(p.pid) in socks[0].name,(p.pid,socks[0])
   env.update(SWAYSOCK=str(socks[0]),WAYLAND_DISPLAY=ways[0].name)
   def msg(*args):return json.loads(sp.check_output(["/usr/bin/swaymsg","-s",str(socks[0]),"-r",*args],env=env))
   out=[]
   for _ in range(40):
    if p.poll() is not None:raise RuntimeError(log.read_text())
    try:out=msg("-t","get_outputs")
    except sp.CalledProcessError:time.sleep(.2);continue
    if len(out)==2:break
    time.sleep(.2)
   else:raise RuntimeError(str(out)+"\n"+log.read_text())
   assert msg("focus output HEADLESS-"+("1" if w==2560 else "2"))[0]["success"]
   assert msg("workspace "+("1" if w==2560 else "XX"))[0]["success"]
   prior=[x for x in msg("-t","get_workspaces") if x["focused"]][0]["name"]
   def nodes():
    a=[msg("-t","get_tree")];b=[]
    while a:
     n=a.pop();b.append(n);a+=n.get("nodes",[])+n.get("floating_nodes",[])
    return b
   def launch(name=None):
    nonlocal child,private_session
    f=d/"company-stage"/f"crt-{label}-{'reattach' if name else 'launch'}.log"
    with f.open("wb") as out:
     cmd=[str(launcher),"--require-pretty-kitty","--kitty-binary",str(kitty),"--pretty-kitty-root",str(shader)]
     if name:cmd+=["--reattach",name]
     child=sp.Popen(cmd,env=env,cwd=project,stdout=out,stderr=sp.STDOUT,start_new_session=True)
     for _ in range(220):
      t=f.read_text(errors="replace");s=re.search(r"CRT daily session: (post-apollo-crt-[0-9a-f]{16})",t);tok=re.search(r"--close ([0-9a-f]{16})",t)
      if s and tok and marker.exists():break
      if child.poll() is not None:raise RuntimeError(t+"\n"+log.read_text())
      if p.poll() is not None:raise RuntimeError(log.read_text())
      time.sleep(.15)
     else:raise RuntimeError(f.read_text()+"\n"+log.read_text())
     session=s.group(1);private_session=session;token=tok.group(1)
     assert not name or name==session
     ns=nodes();terms=[x for x in ns if x.get("app_id")=="post-apollo-crt-daily-"+token];hosts=[x for x in ns if x.get("name")=="Post Apollo CRT "+token]
     assert len(terms)==len(hosts)==1
     term,host=terms[0],hosts[0]
     assert term["focused"] and marker.read_text()==str(project)
     assert [x["name"] for x in msg("-t","get_workspaces") if x["focused"]]==[prior]
     assert not any(x["name"].startswith("crt-daily-") for x in msg("-t","get_workspaces"))
     expected_origin=0 if w==2560 else 2560
     assert host["rect"]["x"]>=expected_origin and host["rect"]["x"]+host["rect"]["width"]<=expected_origin+w
     percent=min(100,(w-20)*100//1390,(h-20)*100//830)
     expect=((1120*percent+50)//100,(550*percent+50)//100)
     assert (term["rect"]["width"],term["rect"]["height"])==expect,(term["rect"],host["rect"])
     assert "CRT aperture verified" in t
     def ui():
      return json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","controlState",token],env=env))
     def wait(pred):
      for _ in range(90):
       try:st=ui()
       except (ValueError,sp.SubprocessError):time.sleep(.1);continue
       if pred(st):return st
       time.sleep(.1)
      raise RuntimeError(str(ui()))
     def rpc(*args):
      return json.loads(sp.check_output(["python3","-B",str(crt/"bin/crt-composed-preview.py"),*args],env=env,timeout=8))
     one=wait(lambda st:st["available"] and len(st["tabs"])==1)
     first=one["active"]
     if args.extra_client:
      other=sp.Popen([str(kitty),"--config","NONE","--single-instance=no","--class","synthetic-extra-client","-o","linux_display_server=wayland",str(zellij),"attach",session],env=env,cwd=project,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
      try:
       for _ in range(80):
        clients=sp.check_output([str(zellij),"--session",session,"action","list-clients"],env=env,text=True).splitlines()
        if len(clients)==3:break
        time.sleep(.1)
       else:raise AssertionError("Second synthetic client did not attach")
       assert not rpc("--state",token)["available"]
       refused=rpc("--action",token,"new",str(first));assert not refused["available"]
       rows=json.loads(sp.check_output([str(zellij),"--session",session,"action","list-tabs","--state","--panes","--json"],env=env))
       assert len(rows)==1
       print("EXTRA CLIENT REFUSED exact tabs unchanged",flush=True)
      finally:
       other.terminate();other.wait(timeout=10)
      for _ in range(80):
       check=rpc("--state",token)
       if check["available"]:break
       time.sleep(.1)
      else:raise AssertionError("Owned original peer did not regain controls")
      assert check["active"]==first
      assert msg(f"[con_id={term['id']}] focus")[0]["success"]
      wait(lambda st:st["available"] and st["active"]==first)
      print("ORIGINAL PEER RETAINED",flush=True)
     body=json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","aperture",token],env=env))
     conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
     conn.connect(str(rt/ways[0].name))
     def u(*v):return struct.pack("="+"I"*len(v),*v)
     def st(v):
      b=v.encode()+b"\0";return u(len(b))+b+b"\0"*((-len(b))%4)
     def send(obj,op,payload=b""):conn.sendall(u(obj,((8+len(payload))<<16)|op)+payload)
     def recv(n):
      b=b""
      while len(b)<n:
       part=conn.recv(n-len(b));assert part;b+=part
      return b
     send(1,1,u(2));send(1,0,u(3));mgr=None;kmgr=None;seat=None
     while True:
      obj,wire=struct.unpack("=II",recv(8));payload=recv((wire>>16)-8)
      if obj==2 and wire&65535==0:
       enum,n=struct.unpack_from("=II",payload)
       iface=payload[8:8+n-1].decode()
       if iface=="zwlr_virtual_pointer_manager_v1":mgr=enum
       if iface=="zwp_virtual_keyboard_manager_v1":kmgr=enum
       if iface=="wl_seat":seat=enum
      if obj==3:break
     assert mgr and kmgr and seat
     send(2,0,u(mgr)+st("zwlr_virtual_pointer_manager_v1")+u(1,4));send(4,0,u(0,5))
     send(2,0,u(seat)+st("wl_seat")+u(1,6))
     send(2,0,u(kmgr)+st("zwp_virtual_keyboard_manager_v1")+u(1,7));send(7,0,u(6,8))
     lib=ctypes.CDLL("libxkbcommon.so.0")
     lib.xkb_context_new.argtypes=[ctypes.c_int];lib.xkb_context_new.restype=ctypes.c_void_p
     lib.xkb_keymap_new_from_names.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_int];lib.xkb_keymap_new_from_names.restype=ctypes.c_void_p
     lib.xkb_keymap_get_as_string.argtypes=[ctypes.c_void_p,ctypes.c_int];lib.xkb_keymap_get_as_string.restype=ctypes.c_char_p
     ctx=lib.xkb_context_new(0);km=lib.xkb_keymap_new_from_names(ctx,None,0);assert km
     data=lib.xkb_keymap_get_as_string(km,1)+b"\0";fd=os.memfd_create("private-crt-keymap");os.write(fd,data);os.lseek(fd,0,0)
     assert conn.sendmsg([u(8,(16<<16)|0,1,len(data))],[(socket.SOL_SOCKET,socket.SCM_RIGHTS,array.array("i",[fd]))])==16
     os.close(fd)
     def stamp():return int(time.monotonic()*1000)&0xffffffff
     def click(px,py):
      send(5,1,u(stamp(),round(px),round(py),3920,1440));send(5,4);time.sleep(.18)
      for pressed in (1,0):send(5,2,u(stamp(),272,pressed));send(5,4);time.sleep(.18)
     controls={p["action"]:p for p in body["deckControls"]}
     def button(action):
      for _ in range(80):
       read=json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","controlStatus",token],env=env))
       if not read["commandBusy"]:break
       time.sleep(.1)
      else:raise AssertionError("Previous native command did not settle")
      p=controls[action];click(host["rect"]["x"]+p["x"],host["rect"]["y"]+p["y"])
     if args.extra_client:
      button("power");conn.close();assert child.wait(timeout=12)==0;child=None
      assert session in sp.check_output([str(zellij),"list-sessions","--no-formatting"],env=env,text=True)
      print("CRT_NATIVE_MULTI_CLIENT_REFUSAL_PASS session retained",flush=True)
      return session
     assert rpc("--action",token,"close",str(first))["reason"]=="REFUSED"
     button("new");second=wait(lambda st:len(st["tabs"])==2)["active"];assert first!=second
     print("NEW PASS",flush=True)
     sp.check_output([str(zellij),"--session",session,"action","new-pane"],env=env,timeout=5)
     wait(lambda st:st["panes"]>=2)
     button("rename");time.sleep(.4)
     for key in (20,18,31,20,28):
      send(8,1,u(stamp(),key,1));time.sleep(.08);send(8,1,u(stamp(),key,0));time.sleep(.08)
     def tabname():
      a=json.loads(sp.check_output([str(zellij),"--session",session,"action","list-tabs","--state","--panes","--json"],env=env,timeout=5))
      return next(x["name"] for x in a if x["tab_id"]==second)
     for _ in range(45):
      if tabname()=="test":break
      time.sleep(.1)
     else:raise AssertionError("actual rename did not reach exact tab")
     print("RENAME PHYSICAL KEY PASS",flush=True)
     def panegeo():
      a=json.loads(sp.check_output([str(zellij),"--session",session,"action","list-panes","--json"],env=env,timeout=5))
      return {x["id"]:(x["pane_content_rows"],x["pane_content_columns"]) for x in a if x["tab_id"]==second and not x["is_plugin"]}
     before=panegeo();button("frame")
     for _ in range(45):
      if panegeo()!=before:break
      time.sleep(.1)
     else:raise AssertionError("actual frame geometry unchanged")
     print("FRAME PIXEL GEOMETRY PASS",flush=True)
     button("full");wait(lambda st:st["fullscreen"]);print("FULL ON PASS",flush=True)
     button("full");wait(lambda st:not st["fullscreen"])
     button("sync");wait(lambda st:st["sync"]);print("SYNC ON PASS",flush=True)
     button("sync");wait(lambda st:not st["sync"])
     button("float");wait(lambda st:st["floating"]);print("FLOAT ON PASS",flush=True)
     button("pin");wait(lambda st:st.get("reason")=="ACKNOWLEDGED");print("PIN CLI ACK PASS (no provider pin flag)",flush=True)
     button("pin");wait(lambda st:st.get("reason")=="ACKNOWLEDGED")
     button("float");wait(lambda st:not st["floating"]);print("FLOAT OFF PASS",flush=True)
     click(host["rect"]["x"]+body["tabDialX"],host["rect"]["y"]+body["tabDialY"]-24)
     wait(lambda st:st["active"]==first);print("TAB PASS",flush=True)
     button("close");time.sleep(.5);assert len(ui()["tabs"])==2
     button("close");wait(lambda st:len(st["tabs"])==1 and st["active"]==second)
     sp.run(["grim","-o","HEADLESS-2" if label=="hdmi" else "HEADLESS-1",str(d/"controls-native.png")],env=env,check=True)
     button("eject")
     conn.close()
     assert child.wait(timeout=12)==0;child=None
     assert session in sp.check_output([str(zellij),"list-sessions","--no-formatting"],env=env,text=True)
     print("CRT_DAILY_EJECT_POINTER_PASS session retained",flush=True)
     assert p.poll() is None and not any(x.get("app_id")=="post-apollo-crt-daily-"+token for x in nodes())
     assert [w["name"] for w in msg("-t","get_workspaces") if w["focused"]]==[prior]
     return session
   name=launch();private_session=name
   if not args.extra_client:launch(name)
   print("CRT_DAILY_CONTROLS_NATIVE_PASS",label,flush=True)
   sp.run([str(zellij),"delete-session","--force",name],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=10)
  finally:
   if child and child.poll() is None:
    child.terminate()
    try:child.wait(timeout=8)
    except sp.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL)
   if private_session:
    sp.run([str(zellij),"delete-session","--force",private_session],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=10)
   if p.poll() is None:p.terminate();p.wait(timeout=8)
   slog.close()
test(args.output,*( (2560,1440) if args.output=="dp" else (1360,768) ))
