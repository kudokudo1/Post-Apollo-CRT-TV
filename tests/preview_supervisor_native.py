import os, pathlib, time, json, subprocess as sp, re, socket, struct
from PIL import Image
run=pathlib.Path(os.environ["XDG_RUNTIME_DIR"]).parent
def msg(*args): return json.loads(sp.check_output(["swaymsg","-r",*args]))
def walk(n,ws=None):
    if n.get("type")=="workspace": ws=n.get("name")
    yield n,ws
    for k in ("nodes","floating_nodes"):
        for ch in n.get(k,[]): yield from walk(ch,ws)
def nodes(): return list(walk(msg("-t","get_tree")))
for _ in range(80):
    old=[(n,w) for n,w in nodes() if n.get("app_id")=="crt-unrelated-synthetic"]
    if len(old)==1:break
    time.sleep(.1)
assert len(old)==1
time.sleep(.8); orig,ws=[(n,w) for n,w in nodes() if n.get("app_id")=="crt-unrelated-synthetic"][0]; oldrect=orig["rect"]
with (run/"launch.log").open("wb") as log:
    p=sp.Popen(["python3","/tmp/crt-source/bin/crt-composed-preview.py"],stdout=log,stderr=sp.STDOUT)
    try:
        token=None
        for _ in range(150):
            text=(run/"launch.log").read_text()
            m=re.search(r"--close ([0-9a-f]{16})",text)
            if m:token=m.group(1);break
            if p.poll() is not None:raise AssertionError(text)
            time.sleep(.1)
        assert token,text
        assert "CRT aperture verified: 1120x550 logical pixels; actual Kitty size receipt agrees." in text
        ns=nodes()
        a=[(n,w) for n,w in ns if n.get("app_id")=="post-apollo-crt-preview-"+token]
        h=[(n,w) for n,w in ns if n.get("name")=="Post-Apollo CRT Pilot "+token]
        assert len(a)==len(h)==1
        assert a[0][1]==h[0][1]=="crt-preview-"+token
        assert a[0][0]["focused"]
        old2=[n for n,w in ns if n.get("id")==orig["id"]][0]
        assert old2["rect"]==oldrect, (oldrect,old2["rect"])
        time.sleep(.75)
        ns=nodes()
        a=[n for n,w in ns if n.get("app_id")=="post-apollo-crt-preview-"+token][0]
        h=[n for n,w in ns if n.get("name")=="Post-Apollo CRT Pilot "+token][0]
        x,y=h["rect"]["x"],h["rect"]["y"]
        assert tuple(h["window_rect"][k] for k in ("x","y","width","height"))==(0,0,1390,830)
        assert tuple(a["rect"][k] for k in ("x","y","width","height"))==(x+30,y+30,1120,550)
        assert tuple(a["window_rect"][k] for k in ("x","y","width","height"))==(0,0,1120,550)
        body=json.loads(sp.check_output(["qs","ipc","--pid",str(h["pid"]),"call",
            "crtPreviewGeometry","aperture",token],timeout=3))
        assert (body["deckWidth"],body["deckHeight"],body["controlScale"])==(1390,220,1)
        assert body["controlsClear"] is True,body
        sp.run(["grim",str(run/"settled.png")],check=True)
        im=Image.open(run/"settled.png").convert("RGB")
        # Sample across exact physical edges, receiver and right side: a stray
        # full-output black Kitty surface would cover these colored chassis pixels.
        for pt in [(x+5,y+30),(x+25,y+30),(x+1150,y+95),
                   (x+1160,y+95),(x+1195,y+165),(x+95,y+594),
                   (x+95,y+610),(x+95,y+625),(x+695,y+765),
                   # Full lower chassis occupies the former transparent corner.
                   (x+1185,y+620),(x+1285,y+640),(x+1385,y+730),
                   (x+1185,y+820),(x+1285,y+820),(x+1385,y+820)]:
            assert max(im.getpixel(pt))>8,(pt,im.getpixel(pt))
        for pt in [(x+31,y+30),(x+95,y+95),(x+1149,y+95),
                   (x+1391,y+815),(x+1370,y+831)]:
            assert max(im.getpixel(pt))<8,(pt,im.getpixel(pt))
        print("Actual screen pixels fit aperture and continuous full lower chassis PASS",flush=True)
        # Real private session owner only. Use native JSON to seed fixture tabs;
        # the actual chassis still selects via Wayland pointer and supervisor RPC.
        home=pathlib.Path(re.search(r"Private preview home retained on exit: (.+)",text).group(1))
        penv=os.environ.copy()
        penv.update(HOME=str(home),XDG_CONFIG_HOME=str(home/"config"),
            XDG_DATA_HOME=str(home/"data"),XDG_CACHE_HOME=str(home/"cache"),
            ZELLIJ_SOCKET_DIR=str(home.parent/"zs"))
        def za(*args):
            return sp.check_output(["zellij","--session","crt-"+token,"action",*args],
                env=penv,cwd=home,timeout=4,text=True)
        def ui():
            return json.loads(sp.check_output(["qs","ipc","--pid",str(h["pid"]),"call",
                "crtPreviewGeometry","controlState",token],timeout=3))
        def wait_state(pred):
            for _ in range(70):
                state=ui()
                if pred(state):return state
                time.sleep(.1)
            raise AssertionError("Timed out awaiting actual owner readback")
        def rpc(*args):
            return json.loads(sp.check_output(["python3","/tmp/crt-source/bin/crt-composed-preview.py",
                *args],timeout=6))
        one=wait_state(lambda z:z["available"] and len(z["tabs"])==1)
        assert one["session"]==1 and one["active"]==one["tabs"][0]["id"]
        assert set(one["tabs"][0])=={"id","number"}
        first=one["active"]
        # Actual native pointer in the private compositor, not a synthetic QML callback.
        conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        conn.connect(str(pathlib.Path(os.environ["XDG_RUNTIME_DIR"])/os.environ["WAYLAND_DISPLAY"]))
        def u(*v): return struct.pack("="+"I"*len(v),*v)
        def st(v):
            b=v.encode()+b"\0";return u(len(b))+b+b"\0"*((-len(b))%4)
        def send(obj,op,payload=b""):
            conn.sendall(u(obj,((8+len(payload))<<16)|op)+payload)
        def recv(n):
            buf=b""
            while len(buf)<n:
                part=conn.recv(n-len(buf)); assert part; buf+=part
            return buf
        send(1,1,u(2));send(1,0,u(3));mgr=None
        while True:
            obj,wire=struct.unpack("=II",recv(8));payload=recv((wire>>16)-8)
            if obj==2 and wire&65535==0:
                name,n=struct.unpack_from("=II",payload)
                if payload[8:8+n-1].decode()=="zwlr_virtual_pointer_manager_v1":mgr=name
            if obj==3:break
        assert mgr
        send(2,0,u(mgr)+st("zwlr_virtual_pointer_manager_v1")+u(1,4));send(4,0,u(0,5))
        def stamp():return int(time.monotonic()*1000)&0xffffffff
        def move(px,py):
            send(5,1,u(stamp(),round(px),round(py),1600,1100));send(5,4)
            time.sleep(.15)
        def click(px,py):
            move(px,py)
            for pressed in (1,0):
                send(5,2,u(stamp(),272,pressed));send(5,4);time.sleep(.15)
        cx=x+body["tabDialX"];cy=y+body["tabDialY"]
        assert x+1180<cx<x+1390 and y+180<cy<y+330
        click(cx+25,cy-14) # blank slot on the disabled single-tab dial
        time.sleep(.4)
        assert rpc("--state",token)["active"]==first
        second=int(za("new-tab","--name","FixtureSecond").strip())
        third=int(za("new-tab","--name","FixtureThird").strip())
        state=wait_state(lambda z:z["available"] and len(z["tabs"])==3 and z["active"]==third)
        assert [t["id"] for t in state["tabs"]]==[first,second,third]
        assert set(state)=={"kind","version","available","reason","session","tabs","active","panes","fullscreen","sync","floating"}
        stale=rpc("--select-tab",token,str(first),str(first))
        assert stale["reason"]=="STALE" and stale["active"]==third
        click(cx,cy-27) # exact first physical detent
        wait_state(lambda z:z["available"] and z["active"]==first)
        assert rpc("--state",token)["active"]==first
        assert next(n for n,w in nodes() if n["id"]==a["id"])["focused"]
        # A wheel step rotates to the next exact stable tab.
        move(cx,cy)
        send(5,5,u(0));send(5,7,u(stamp(),0,15*256,1));send(5,4)
        wait_state(lambda z:z["available"] and z["active"]==second)
        assert rpc("--state",token)["active"]==second
        # Blank detents must not dispatch even with multiple available tabs.
        click(cx,cy+27)
        time.sleep(.35)
        assert rpc("--state",token)["active"]==second
        conn.close()
        sp.run(["grim",str(run/"live-tab-state.png")],check=True)
        print("CRT native TAB click/wheel, disabled/blank/stale refusal, exact QML state and owned focus PASS",flush=True)
        sp.run(["python3","/tmp/crt-source/bin/crt-composed-preview.py","--close",token],check=True)
        assert p.wait(timeout=12)==0
        ns=nodes()
        assert not any(n.get("app_id")=="post-apollo-crt-preview-"+token or n.get("name")=="Post-Apollo CRT Pilot "+token for n,w in ns)
        old2=[n for n,w in ns if n.get("id")==orig["id"]][0]
        assert old2["rect"]==oldrect, (oldrect,old2["rect"])
        assert [x["name"] for x in msg("-t","get_workspaces") if x["focused"]]==[ws]
        print("PREVIEW exact actor placement, unrelated original geometry, scoped close and workspace restoration PASS",run)
    finally:
        if p.poll() is None:p.terminate();p.wait(timeout=10)
