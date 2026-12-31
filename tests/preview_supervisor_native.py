import os, pathlib, time, json, subprocess as sp, re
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
