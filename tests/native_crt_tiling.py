"""Actual opt-in private SwayPX native CRT/ordinary multi-tile integration."""
import os, tempfile, pathlib, subprocess as sp, time, json, re, signal, shutil, socket, struct
from pathlib import Path
import argparse
import resource
ROOT=Path(__file__).resolve().parents[1]
parser=argparse.ArgumentParser(description="Private native CRT multi-tile witness")
parser.add_argument("--sway",type=Path,required=True)
parser.add_argument("--kitty",type=Path,required=True)
parser.add_argument("--zellij",type=Path,required=True)
parser.add_argument("--autotiling",type=Path,required=True)
parser.add_argument("--pretty-root",type=Path,required=True)
parser.add_argument("--render-device",required=True)
parser.add_argument("--artifacts",type=Path,required=True)
parser.add_argument("--output",choices=("dp","hdmi","both"),default="both")
args=parser.parse_args()
assert os.environ.get("PA_CRT_PRIVATE")=="HEADLESS_ONLY"
assert not any(os.environ.get(k) for k in ("SWAYSOCK","WAYLAND_DISPLAY","DISPLAY"))
assert all(p.is_absolute() and p.is_file() for p in (args.sway,args.kitty,args.zellij,args.autotiling))
assert args.pretty_root.is_absolute() and args.pretty_root.is_dir()
resource.setrlimit(resource.RLIMIT_CORE,(0,0))
d=args.artifacts.resolve();d.mkdir(mode=0o700);(d/"stage").mkdir(mode=0o700)
crt=ROOT
sway=args.sway;kitty=args.kitty;zellij=args.zellij;shader=args.pretty_root
launcher=crt/"bin/post-apollo-crt-terminal"
(d/"screen-grid.py").write_text("import os,sys,time\nfrom pathlib import Path\np=Path(sys.argv[1]).parent/'tty-size'\np.with_name('tty-first').write_text(str(os.get_terminal_size()))\nwhile True:\n    w,h=os.get_terminal_size()\n    p.write_text(f'{w}x{h}')\n    text='\\x1b[2J\\x1b[H'\n    for r in range(1,h+1):\n        text+=f'\\x1b[{r};1H'+''.join(str((c//10)%10) if c%10==0 else str(c%10) for c in range(1,w+1))\n    sys.stdout.write(text);sys.stdout.flush();time.sleep(0.8)\n")
def test(label,w,h):
 with tempfile.TemporaryDirectory(prefix="pa-crt-",dir="/dev/shm") as run:
  r=Path(run);home=r/"h";rt=r/"r";config=home/"config";data=home/"data";cache=home/"cache";zs=r/"zs"
  for p in [home,rt,config,data,cache,zs,config/"kitty",config/"zellij"]:p.mkdir(mode=0o700)
  project=home/"project";project.mkdir()
  marker=r/"shell-proof";shell=r/"test-shell";records=r/"records";records.mkdir()
  shell.write_text(f"#!/bin/bash\nmkdir -p {records}/$ZELLIJ_SESSION_NAME\nprintf %s \"$PWD\" > {records}/$ZELLIJ_SESSION_NAME/marker\nexec /usr/bin/python3 {d}/screen-grid.py {records}/$ZELLIJ_SESSION_NAME/marker\n");shell.chmod(0o700)
  (config/"kitty/kitty.conf").write_text("font_size 11\nfont_family family=\"GohuFont 11 Nerd Font Mono\"\nbackground #1B0623\n")
  (config/"zellij/config.kdl").write_text(f"default_shell \"{shell}\"\nshow_startup_tips false\n")
  env={"HOME":str(home),"XDG_RUNTIME_DIR":str(rt),"XDG_CONFIG_HOME":str(config),"XDG_DATA_HOME":str(data),"XDG_CACHE_HOME":str(cache),"PATH":str(zellij.parent)+":/usr/bin","USER":os.environ.get("USER","test"),"LOGNAME":os.environ.get("USER","test"),"SHELL":str(shell),"HISTFILE":"/dev/null","TMPDIR":"/dev/shm","LANG":"C.UTF-8","ZELLIJ_SOCKET_DIR":str(zs),"DBUS_SESSION_BUS_ADDRESS":f"unix:path={r}/no-bus","DBUS_SYSTEM_BUS_ADDRESS":f"unix:path={r}/no-system-bus","PIPEWIRE_RUNTIME_DIR":str(r),"PIPEWIRE_REMOTE":"no-pipewire","XDG_CURRENT_DESKTOP":"sway","XDG_SESSION_TYPE":"wayland","LD_LIBRARY_PATH":os.environ.get("LD_LIBRARY_PATH",""),"WLR_BACKENDS":"headless","WLR_HEADLESS_OUTPUTS":"2","WLR_LIBINPUT_NO_DEVICES":"1","WLR_RENDER_DRM_DEVICE":args.render_device,"WLR_RENDERER_FORCE_SOFTWARE":"1","WLR_RENDERER_ALLOW_SOFTWARE":"1","LIBGL_ALWAYS_SOFTWARE":"1","EGL_PLATFORM":"surfaceless"}
  conf=r/"config";conf.write_text(f"xwayland disable\noutput HEADLESS-1 mode 2560x1440 position 0,0\noutput HEADLESS-2 mode 1360x768 position 2560,0\nworkspace 1 output HEADLESS-1\nworkspace XX output HEADLESS-2\nfocus_follows_mouse no\nanimation_duration_ms 250\nanimation open CRT\nanimation close CRT\ndefault_border pixel 2px\ndefault_floating_border pixel 4px\n")
  log=d/"stage"/f"crt-{label}-sway.log";slog=log.open("wb")
  senv=dict(env)
  for key in ("WLR_RENDERER_FORCE_SOFTWARE","LIBGL_ALWAYS_SOFTWARE","EGL_PLATFORM"):senv.pop(key,None)
  p=sp.Popen([str(sway),"-c",str(conf)],env=senv,cwd=home,stdout=slog,stderr=sp.STDOUT,start_new_session=True)
  children=[];sessions=[];sentinel=None;auto=None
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
   def walk(n,w=None):
    if n.get("type")=="workspace":w=n["name"]
    yield n,w
    for c in n.get("nodes",[])+n.get("floating_nodes",[]):yield from walk(c,w)
   def inventory():return list(walk(msg("-t","get_tree")))
   def wait(fn,seconds=12):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
     if p.poll() is not None:raise RuntimeError(log.read_text())
     try:result=fn()
     except (ValueError,sp.SubprocessError):time.sleep(.12);continue
     if result:return result
     time.sleep(.12)
    print("SYNTHETIC TREE",[(n.get("id"),n.get("type"),n.get("name"),w,n.get("rect"),n.get("window_rect"),[c.get("id") for c in n.get("nodes",[])]) for n,w in inventory() if n.get("type") in ("con","workspace")],flush=True);raise AssertionError("native geometry did not settle")
   def tup(n,key="rect"):
    a=n[key];return tuple(a[k] for k in ("x","y","width","height"))
   def inspect(token):
    ns=inventory()
    hs=[(n,w) for n,w in ns if n.get("name")=="Post Apollo CRT "+token]
    gs=[(n,w) for n,w in ns if n.get("app_id")=="post-apollo-crt-daily-"+token]
    if len(hs)!=1 or len(gs)!=1:return None
    host,hw=hs[0];guest,gw=gs[0]
    parents=[(n,w) for n,w in ns if n.get("type")=="con" and [c.get("id") for c in n.get("nodes",[])]==[host["id"],guest["id"]]]
    if len(parents)!=1:return None
    group,workspace=parents[0]
    if hw!=gw or hw!=workspace:return None
    x,y,pw,ph=tup(group);pct=max(1,min(100,pw*100//1390,ph*100//830));inset=(30*pct+50)//100
    target=(x+inset,y+inset,pw-(210*pct+50)//100-2*inset,ph-(220*pct+50)//100-2*inset)
    if tup(host)!=tup(group) or tup(guest)!=target:return None
    if tup(host,"window_rect")!=(0,0,pw,ph) or tup(guest,"window_rect")!=(0,0,target[2],target[3]):return None
    return group,host,guest,workspace
   def overlap(a,b):
    ax,ay,aw,ah=a;bx,by,bw,bh=b
    return max(ax,bx)<min(ax+aw,bx+bw) and max(ay,by)<min(ay+ah,by+bh)
   def launch(index,name=None):
    f=d/"stage"/f"crt-{label}-{index}.log"
    with f.open("wb") as out:
     cmd=[str(launcher),"--require-pretty-kitty","--kitty-binary",str(kitty),"--pretty-kitty-root",str(shader)]
     if name:cmd+=["--reattach",name]
     child=sp.Popen(cmd,env=env,cwd=project,stdout=out,stderr=sp.STDOUT,start_new_session=True);children.append(child)
     for _ in range(250):
      t=f.read_text(errors="replace");s=re.search(r"CRT daily session: (post-apollo-crt-[0-9a-f]{16})",t);tok=re.search(r"--close ([0-9a-f]{16})",t)
      request=re.search(r"CRT daily requested session: (post-apollo-crt-[0-9a-f]{16})",t)
      if request and request.group(1) not in sessions:sessions.append(request.group(1))
      if s and tok and all((records/s.group(1)/f).exists() for f in ("marker","tty-first","tty-size")):break
      if child.poll() is not None:raise RuntimeError(t)
      time.sleep(.15)
     else:raise RuntimeError(f.read_text())
     token=tok.group(1);session=s.group(1)
     assert "CRT native tile admitted" in t and (not name or name==session)
     group,host,guest,workspace=wait(lambda:inspect(token))
     if not name:
      directory=records/session
      m=re.fullmatch(r"os.terminal_size\(columns=(\d+), lines=(\d+)\)",(directory/"tty-first").read_text())
      assert m and "x".join(m.groups())==(directory/"tty-size").read_text(),(directory/"tty-first").read_text()
     print("CRT UNIT",label,index,tup(group),tup(guest),workspace,flush=True)
     return token,session,child
   def close(item):
    token,session,child=item
    sp.run([str(crt/"bin/crt-composed-preview.py"),"--close",token],env=env,cwd=project,check=True,timeout=12)
    assert child.wait(timeout=15)==0
    assert not any(n.get("app_id")=="post-apollo-crt-daily-"+token for n,w in inventory())
    assert session in sp.check_output([str(zellij),"list-sessions","--no-formatting"],env=env,text=True)
   def pointer_controls(item):
    token,session,_=item;group,host,guest,workspace=wait(lambda:inspect(token))
    def ui():return json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","controlState",token],env=env))
    def state(pred):
     return wait(lambda:(x if pred(x:=ui()) else None))
    print("CONTROL_BEGIN",workspace,ui(),flush=True)
    initial=state(lambda x:x["available"] and len(x["tabs"])==1);first=initial["active"]
    body=json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","aperture",token],env=env))
    conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);conn.connect(str(rt/ways[0].name))
    def u(*v):return struct.pack("="+"I"*len(v),*v)
    def st(v):
     b=v.encode()+b"\0";return u(len(b))+b+b"\0"*((-len(b))%4)
    def send(obj,op,payload=b""):conn.sendall(u(obj,((8+len(payload))<<16)|op)+payload)
    def recv(n):
     b=b""
     while len(b)<n:
      part=conn.recv(n-len(b));assert part;b+=part
     return b
    send(1,1,u(2));send(1,0,u(3));mgr=None
    while True:
     obj,wire=struct.unpack("=II",recv(8));payload=recv((wire>>16)-8)
     if obj==2 and wire&65535==0:
      enum,n=struct.unpack_from("=II",payload)
      if payload[8:8+n-1].decode()=="zwlr_virtual_pointer_manager_v1":mgr=enum
     if obj==3:break
    assert mgr
    send(2,0,u(mgr)+st("zwlr_virtual_pointer_manager_v1")+u(1,4));send(4,0,u(0,5))
    def stamp():return int(time.monotonic()*1000)&0xffffffff
    controls={v["action"]:v for v in body["deckControls"]}
    def click(action):
     wait(lambda:not json.loads(sp.check_output(["qs","ipc","--pid",str(host["pid"]),"call","crtPreviewGeometry","controlStatus",token],env=env))["commandBusy"])
     pt=controls[action];px=host["rect"]["x"]+pt["x"];py=host["rect"]["y"]+pt["y"]
     send(5,1,u(stamp(),round(px),round(py),3920,1440));send(5,4);time.sleep(.18)
     for pressed in (1,0):
      send(5,2,u(stamp(),272,pressed));send(5,4);time.sleep(.18)
    try:
     click("new");print("CONTROL_NEW_CLICK",workspace,ui(),flush=True);second=state(lambda x:len(x["tabs"])==2)["active"];assert second!=first
     click("close");time.sleep(.5);print("CONTROL_CLOSE_ARM",workspace,ui(),flush=True);assert len(ui()["tabs"])==2
     click("close");state(lambda x:len(x["tabs"])==1 and x["active"]==first)
     assert wait(lambda:inspect(token))[0]["id"]==group["id"]
     print("CRT TILED POINTER NEW/CLOSE PASS",workspace,tup(group),flush=True)
    finally:conn.close()

   # Actual operator autotiling executable, strictly private compositor endpoint.
   auto=sp.Popen([str(args.autotiling)],env=env,cwd=home,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
   sentinel=sp.Popen([str(kitty),"--config","NONE","--single-instance=no","--class","crt-tile-synthetic-neighbor","-o","linux_display_server=wayland","/usr/bin/bash","--noprofile","--norc"],env=env,cwd=project,stdout=sp.DEVNULL,stderr=sp.DEVNULL)
   ordinary=wait(lambda:next((n for n,w in inventory() if n.get("app_id")=="crt-tile-synthetic-neighbor"),None))
   a=launch("first");g1=wait(lambda:inspect(a[0]));before=tup(g1[0])
   b=launch("second");g1=wait(lambda:inspect(a[0]));g2=wait(lambda:inspect(b[0]))
   ordinary2=next(n for n,ws in inventory() if n["id"]==ordinary["id"])
   assert tup(g1[0])!=before
   assert not any(overlap(x,y) for x,y in ((tup(g1[0]),tup(g2[0])),(tup(g1[0]),tup(ordinary2)),(tup(g2[0]),tup(ordinary2))))
   assert not any(n.get("floating_nodes") and any(c.get("id") in [g1[1]["id"],g1[2]["id"],g2[1]["id"],g2[2]["id"]] for c in n["floating_nodes"]) for n,w in inventory())
   time.sleep(4);sp.run(["grim","-o","HEADLESS-1" if label=="dp" else "HEADLESS-2",str(d/f"multi-{label}.png")],env=env,check=True)
   print("CRT MULTIPLE AUTO-TILE + ordinary neighbor PASS",label,flush=True)
   pointer_controls(b)
   destination="XX" if prior=="1" else "1"
   assert msg(f"[con_id={g2[2]['id']}] move container to workspace {destination}")[0]["success"]
   g2=wait(lambda:(x if (x:=inspect(b[0])) and x[3]==destination else None))
   g1=wait(lambda:inspect(a[0]));assert g1[3]==prior
   assert next(w for n,w in inventory() if n["id"]==ordinary["id"])==prior
   assert msg(f"workspace {destination}")[0]["success"]
   time.sleep(1)
   pointer_controls(b)
   stamp=(records/b[1]/"marker").stat().st_mtime_ns
   close(b)
   b2=launch("reattach",b[1]);assert wait(lambda:inspect(b2[0]))[3]==destination
   assert (records/b[1]/"marker").stat().st_mtime_ns==stamp
   close(b2)
   assert msg(f"workspace {prior}")[0]["success"]
   close(a)
   assert next(n for n,w in inventory() if n["id"]==ordinary["id"])
   print("CRT CROSS-MONITOR REATTACH + ordinary retained PASS",label,flush=True)
  finally:
   for child in children:
    if child.poll() is None:
     child.terminate()
     try:child.wait(timeout=8)
     except sp.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL)
   for session in sessions:
    sp.run([str(zellij),"delete-session","--force",session],env=env,stdout=sp.DEVNULL,stderr=sp.DEVNULL,timeout=10)
   for actor in (sentinel,auto):
    if actor and actor.poll() is None:actor.terminate();actor.wait(timeout=8)
   if p.poll() is None:p.terminate();p.wait(timeout=8)
   slog.close()

for label in (("hdmi","dp") if args.output=="both" else (args.output,)):
 test(label,*( (2560,1440) if label=="dp" else (1360,768) ))
