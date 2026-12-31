#!/usr/bin/env python3
"""Private nested compositor fixture. Never run against a daily Sway socket."""
import json, os, pathlib, subprocess as sp, sys, time
run = pathlib.Path(os.environ["XDG_RUNTIME_DIR"])
assert os.environ["PA_CRT_PRIVATE"] == "HEADLESS_ONLY"
assert str(run).startswith("/var/tmp/pa-crt-pilot.")
sock = list(run.glob("sway-ipc.*.sock"))
assert len(sock) == 1
os.environ["SWAYSOCK"] = str(sock[0])
def msg(*args):
    return json.loads(sp.check_output(["swaymsg", "-s", str(sock[0]), "-r", *args]))
def walk(n):
    yield n
    for k in ("nodes", "floating_nodes"):
        for child in n.get(k, []): yield from walk(child)
def pick(pred):
    for _ in range(100):
        found = [n for n in walk(msg("-t", "get_tree")) if pred(n)]
        if len(found) == 1: return found[0]
        if len(found) > 1: raise AssertionError("ambiguous fixture actor")
        time.sleep(.1)
    raise AssertionError([(n.get("name"),n.get("app_id"),n.get("pid")) for n in walk(msg("-t", "get_tree")) if n.get("pid")])
def cmd(node, command):
    result = msg(f'[con_id={node["id"]}] {command}')
    assert all(r["success"] for r in result), result
def rect(node):
    return tuple(node["rect"][k] for k in ("x","y","width","height"))
def place(node, geometry):
    x,y,w,h=geometry
    cmd(node, f"floating enable, border none, resize set width {w} px height {h} px, move absolute position {x} px {y} px")
def wait_rect(node, r):
    n=pick(lambda x:x["id"]==node["id"])
    for _ in range(30):
        if rect(n)==r: return n
        time.sleep(.1); n=pick(lambda x:x["id"]==node["id"])
    raise AssertionError((rect(n),r))
token=os.environ["PA_CRT_PILOT_TOKEN"]
host=pick(lambda n:n.get("name")=="Post-Apollo CRT Pilot "+token)
terminal=pick(lambda n:n.get("app_id")=="post-apollo-crt-fixture-"+token)
assert host["pid"]!=terminal["pid"]
for x,y,w,h in ((80,70,1110,830),(160,110,1240,870),(120,80,1110,830)):
    place(host,(x,y,w,h)); time.sleep(.7); place(terminal,(x+30,y+30,w-270,h-280))
    wait_rect(host,(x,y,w,h)); wait_rect(terminal,(x+30,y+30,w-270,h-280))
    time.sleep(.7); cmd(terminal,"focus"); assert pick(lambda n:n["id"]==terminal["id"])["focused"]
    print("EXACT_PAIR", (x,y,w,h), (x+30,y+30,w-270,h-280), flush=True)
sp.run(["grim", str(run/"actual-crt.png")],check=True)
print("CRT geometry and genuine Kitty focus passed; no atomic drag claim",flush=True)
# wait for both clients to paint, and prove actual glass/host pixel separation.
time.sleep(1.2)
sp.run(["grim",str(run/"settled-crt.png")],check=True)
# Real pointer click from chassis focus onto transparent glass must reach Kitty.
import socket, struct
s=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
s.connect(str(run/os.environ["WAYLAND_DISPLAY"]))
def u(*v): return struct.pack("="+"I"*len(v),*v)
def st(v):
    b=v.encode()+b"\0"; return u(len(b))+b+b"\0"*((-len(b))%4)
def send(obj,op,p=b""): s.sendall(u(obj,((8+len(p))<<16)|op)+p)
def recv(n):
    b=b""
    while len(b)<n: b+=s.recv(n-len(b))
    return b
send(1,1,u(2));send(1,0,u(3));mgr=None
while True:
    obj,h=struct.unpack("=II",recv(8)); p=recv((h>>16)-8)
    if obj==2 and h&65535==0:
        name,n=struct.unpack_from("=II",p)
        if p[8:8+n-1].decode()=="zwlr_virtual_pointer_manager_v1": mgr=name
    if obj==3: break
assert mgr
send(2,0,u(mgr)+st("zwlr_virtual_pointer_manager_v1")+u(1,4)); send(4,0,u(0,5))
cmd(host,"focus"); time.sleep(.2)
assert pick(lambda n:n["id"]==host["id"])["focused"]
send(5,1,u(int(time.monotonic()*1000)&0xffffffff,400,340,1600,1100));send(5,4)
time.sleep(.15)
for state in (1,0):
    send(5,2,u(int(time.monotonic()*1000)&0xffffffff,272,state));send(5,4);time.sleep(.2)
assert pick(lambda n:n["id"]==terminal["id"])["focused"],"glass pointer failed to focus Kitty"
print("ACTUAL_APERTURE_POINTER PASS",flush=True)
