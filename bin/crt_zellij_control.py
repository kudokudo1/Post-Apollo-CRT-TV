"""Bounded existing Zellij CLI adapter for one supervisor-owned private preview."""
import json
import os
from pathlib import Path
import selectors
import stat
import subprocess
import time

MAX_RAW=128*1024
MAX_TABS=128
MAX_ID=2**31-1
KIND="crt-zellij-state"

def empty(reason="UNAVAILABLE"):
    return {"kind":KIND,"version":1,"available":False,"reason":reason,
            "session":0,"tabs":[],"active":None,"panes":0,
            "fullscreen":False,"sync":False,"floating":False}

def integer(val, high=MAX_ID):
    if type(val) is not int or not 0<=val<=high:
        raise ValueError("Invalid Zellij numeric field")
    return val

def flag(val):
    if type(val) is not bool:
        raise ValueError("Invalid Zellij state flag")
    return val

def snapshot(raw):
    # Project only immutable numeric identity and factual flags. No names,
    # command, cwd, contents, client IDs, environment or raw JSON leave here.
    if not isinstance(raw,list) or not 1<=len(raw)<=MAX_TABS:
        raise ValueError("Invalid tab inventory")
    rows=[]
    for t in raw:
        if not isinstance(t,dict): raise ValueError("Invalid tab row")
        rows.append({"id":integer(t["tab_id"]), "position":integer(t["position"],MAX_TABS-1),
                     "active":flag(t["active"]),
                     "panes":integer(t["selectable_tiled_panes_count"],65535)+integer(t["selectable_floating_panes_count"],65535),
                     "fullscreen":flag(t["is_fullscreen_active"]),
                     "sync":flag(t["is_sync_panes_active"]),
                     "floating":flag(t["are_floating_panes_visible"])})
    rows.sort(key=lambda t:t["position"])
    if [t["position"] for t in rows]!=list(range(len(rows))) or len({t["id"] for t in rows})!=len(rows):
        raise ValueError("Ambiguous tab inventory")
    active=[r for r in rows if r["active"]]
    if len(active)!=1: raise ValueError("No exact active tab")
    a=active[0]
    return {"kind":KIND,"version":1,"available":True,"reason":"READY",
            "session":1,"tabs":[{"id":r["id"],"number":r["position"]+1} for r in rows],
            "active":a["id"],"panes":a["panes"],"fullscreen":a["fullscreen"],
            "sync":a["sync"],"floating":a["floating"]}

def bounded_command(argv,env,cwd):
    # A provider may block or return too much data. Never use shell=True or
    # log stderr/stdout, and cap bytes before deserializing.
    p=subprocess.Popen(argv,env=env,cwd=cwd,stdout=subprocess.PIPE,
                       stderr=subprocess.DEVNULL)
    data=bytearray()
    until=time.monotonic()+1.4
    try:
        with selectors.DefaultSelector() as sel:
            sel.register(p.stdout,selectors.EVENT_READ)
            while True:
                remaining=until-time.monotonic()
                if remaining<=0 or not sel.select(remaining):
                    raise TimeoutError()
                piece=os.read(p.stdout.fileno(),4096)
                if not piece: break
                data.extend(piece)
                if len(data)>MAX_RAW: raise ValueError("Oversized provider result")
        if p.wait(timeout=max(.01,until-time.monotonic()))!=0:
            raise RuntimeError("Provider refused")
        return bytes(data)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait(timeout=1)
        p.stdout.close()

class PrivateZellij:
    def __init__(self,binary,name,env,cwd,root,term):
        self.binary,self.name,self.env,self.cwd,self.term=binary,name,dict(env),cwd,term
        self.root=Path(root)
        self.socket_dir=self.root/"zs"
        self.identity=self.socket_dir.stat()
        self.session_endpoint=None
        self.session_identity=None
        if (self.env.get("ZELLIJ_SOCKET_DIR")!=str(self.socket_dir)
                or not stat.S_ISDIR(self.identity.st_mode)
                or self.identity.st_uid!=os.getuid()
                or self.identity.st_mode&0o077):
            raise RuntimeError("Invalid owned preview socket namespace")
    def command(self,*args):
        s=self.socket_dir.lstat()
        if (self.term.poll() is not None or stat.S_ISLNK(s.st_mode)
                or (s.st_dev,s.st_ino,s.st_uid)!=(self.identity.st_dev,self.identity.st_ino,self.identity.st_uid)
                or s.st_mode&0o077):
            raise RuntimeError("Preview source retired")
        if self.session_endpoint is None:
            # Zellij's versioned socket subdirectory is private to this launch.
            # Bind one actual exact socket, then never adopt a replacement.
            parents=[self.socket_dir]
            for child in self.socket_dir.iterdir():
                c=child.lstat()
                if stat.S_ISDIR(c.st_mode) and c.st_uid==os.getuid() and not c.st_mode&0o077:
                    parents.append(child)
            matches=[]
            for parent in parents:
                endpoint=parent/self.name
                try: e=endpoint.lstat()
                except FileNotFoundError: continue
                if stat.S_ISSOCK(e.st_mode) and e.st_uid==os.getuid():
                    matches.append((endpoint,e))
            if len(matches)!=1: raise RuntimeError("No unique native session socket")
            self.session_endpoint,self.session_identity=matches[0]
        e=self.session_endpoint.lstat()
        if (not stat.S_ISSOCK(e.st_mode) or (e.st_dev,e.st_ino,e.st_uid)!=
                (self.session_identity.st_dev,self.session_identity.st_ino,self.session_identity.st_uid)):
            raise RuntimeError("Exact native session socket retired")
        return bounded_command([self.binary,"--session",self.name,"action",*args],self.env,self.cwd)
    def state(self):
        try: return snapshot(json.loads(self.command("list-tabs","--state","--panes","--json")))
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError):
            return empty()
    def select(self,target,expected):
        before=self.state()
        if not before["available"]: return before
        try:
            target=integer(target); expected=integer(expected)
        except ValueError: return {**before,"reason":"REFUSED"}
        if expected!=before["active"] or not any(t["id"]==target for t in before["tabs"]):
            return {**before,"reason":"STALE"}
        if target==expected: return before
        try: self.command("go-to-tab-by-id",str(target))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            return empty("OUTCOME UNKNOWN")
        after=self.state()
        if not after["available"] or after["active"]!=target:
            return empty("OUTCOME UNKNOWN")
        return after
