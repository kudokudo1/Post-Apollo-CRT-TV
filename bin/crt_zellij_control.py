"""Bounded existing Zellij CLI adapter for one supervisor-owned private preview."""
import json
import os
import re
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
    def __init__(self,binary,name,env,cwd,root,term,*,daily=False):
        self.binary,self.name,self.env,self.cwd,self.term=binary,name,dict(env),cwd,term
        self.root=Path(root)
        self.daily=daily
        self.client_id=None
        self.client_pane=None
        self.native_client=None
        self.binary_identity=Path(binary).stat() if daily else None
        self.close_armed=None
        self.socket_dir=(Path(env.get("ZELLIJ_SOCKET_DIR") or str(Path(env["XDG_RUNTIME_DIR"])/"zellij"))
                         if daily else self.root/"zs")
        self.identity=self.socket_dir.stat()
        self.session_endpoint=None
        self.session_identity=None
        if ((not daily and self.env.get("ZELLIJ_SOCKET_DIR")!=str(self.socket_dir))
                or not stat.S_ISDIR(self.identity.st_mode)
                or self.identity.st_uid!=os.getuid()
                or self.identity.st_mode&0o077):
            raise RuntimeError("Invalid owned preview socket namespace")
    def exact_native_client(self):
        if self.term.poll() is not None or self.session_endpoint is None:
            raise RuntimeError("Daily terminal or endpoint retired")
        # ss is read-only, restricted to the exact pinned AF_UNIX server path.
        # Its local inode is the connected server end; the unnamed peer inode
        # must be held by the actual Zellij executable under owned Kitty.
        endpoint=str(self.session_endpoint)
        if not re.fullmatch(r"/[A-Za-z0-9_./-]+",endpoint):
            raise RuntimeError("Unsupported native socket path")
        raw=bounded_command(["/usr/bin/ss","-H","-xn","src",endpoint],self.env,self.cwd)
        rows=raw.decode("utf-8").splitlines()
        if len(rows)!=1:raise RuntimeError("No exclusive native terminal peer")
        columns=rows[0].split()
        if (len(columns)!=8 or columns[0:2]!=["u_str","ESTAB"]
                or columns[4]!=endpoint or not columns[5].isdigit()
                or columns[6]!="*" or not columns[7].isdigit()):
            raise RuntimeError("Unrecognized native terminal peer")
        peer=int(columns[7])
        if peer<=0:raise RuntimeError("Missing native peer inode")
        proc=Path("/proc")/str(self.term.pid)
        children=(proc/"task"/str(self.term.pid)/"children").read_text().split()
        if len(children)>32 or any(not x.isdigit() for x in children):
            raise RuntimeError("Invalid owned terminal process inventory")
        matches=[]
        for pid in children:
            child=Path("/proc")/pid
            try:
                if child.stat().st_uid!=os.getuid():continue
                executable=(child/"exe").stat()
                if (executable.st_dev,executable.st_ino)!=(self.binary_identity.st_dev,self.binary_identity.st_ino):
                    continue
                # /proc/stat field 22 (birth), and field 4 (parent).
                fields=(child/"stat").read_text().rsplit(")",1)[1].split()
                if len(fields)<20 or int(fields[1])!=self.term.pid:continue
                birth=int(fields[19])
                fds=list((child/"fd").iterdir())
                if len(fds)>256:raise RuntimeError("Owned client descriptor bound")
                if any(os.readlink(fd)==f"socket:[{peer}]" for fd in fds):
                    matches.append((int(pid),birth,peer))
            except (FileNotFoundError,ProcessLookupError,PermissionError,ValueError,IndexError):
                continue
        if len(matches)!=1:raise RuntimeError("Native peer is not the owned Kitty client")
        if self.native_client is None:self.native_client=matches[0]
        elif self.native_client!=matches[0]:raise RuntimeError("Exact native client retired")
        return self.native_client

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
        if self.daily:self.exact_native_client()
        return bounded_command([self.binary,"--session",self.name,"action",*args],self.env,self.cwd)
    def state(self):
        try:
            if self.daily:
                rows=self.command("list-clients").decode("utf-8").splitlines()
                if len(rows)!=2 or rows[0].split()!=["CLIENT_ID","ZELLIJ_PANE_ID","RUNNING_COMMAND"]:
                    raise RuntimeError("No unique daily client")
                match=re.fullmatch(r"([0-9]{1,10})\s+((?:terminal|plugin)_[0-9]{1,10})\s+.*",rows[1])
                if not match:raise RuntimeError("No exact daily client")
                client=int(match[1])
                if self.client_id is None:self.client_id=client
                elif self.client_id!=client:raise RuntimeError("Daily client retired")
                self.client_pane=match[2]
            return snapshot(json.loads(self.command("list-tabs","--state","--panes","--json")))
        except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError):
            return empty()
    def verified_state(self,predicate,seconds=2.5):
        # A just-completed CLI command can leave a short-lived native peer
        # during disconnect. Never relax custody or replay the action:
        # independently retry only readback of the original pinned client.
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            after=self.state()
            if after["available"]:
                try:
                    if predicate(after):return after
                except (OSError,ValueError,KeyError,TypeError,RuntimeError,subprocess.SubprocessError):
                    pass
            time.sleep(.05)
        return empty("OUTCOME UNKNOWN")

    def select(self,target,expected):
        if self.daily:self.close_armed=None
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
        return self.verified_state(lambda after:after["active"]==target)


    def pane_geometry(self,tab):
        rows=json.loads(self.command("list-panes","--json"))
        if not isinstance(rows,list) or len(rows)>1024:raise ValueError("Invalid pane inventory")
        result={}
        for p in rows:
            if p.get("tab_id")!=tab or not p.get("is_selectable") or p.get("is_suppressed"):continue
            ident=("plugin_" if flag(p["is_plugin"]) else "terminal_")+str(integer(p["id"]))
            if ident in result:raise ValueError("Duplicate pane identity")
            result[ident]={"floating":flag(p["is_floating"]),
                "geometry":tuple(integer(p[k],65535) for k in
                ("pane_x","pane_y","pane_rows","pane_columns","pane_content_x","pane_content_y","pane_content_rows","pane_content_columns"))}
        return result

    def rename(self,expected,name):
        before=self.state()
        if not before["available"]:return before
        if not self.daily or before["active"]!=expected:return {**before,"reason":"STALE"}
        if (not isinstance(name,str) or not name.strip() or len(name.encode("utf-8"))>48
                or any(ord(c)<32 or ord(c)==127 for c in name)):
            return {**before,"reason":"REFUSED"}
        try:
            self.command("rename-tab-by-id",str(expected),name)
            def renamed(after):
                if after["active"]!=expected:return False
                rows=json.loads(self.command("list-tabs","--state","--panes","--json"))
                chosen=[r for r in rows if r.get("tab_id")==expected]
                return len(chosen)==1 and chosen[0].get("name")==name
            return self.verified_state(renamed)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            return empty("OUTCOME UNKNOWN")

    def operate(self,action,expected):
        before=self.state()
        if not before["available"]:return before
        if not self.daily or before["active"]!=expected:
            return {**before,"reason":"STALE"}
        ids={r["id"] for r in before["tabs"]}
        if action=="arm-close":
            if len(ids)<2:return {**before,"reason":"REFUSED"}
            self.close_armed=(expected,time.monotonic())
            return before
        if action=="close":
            arm=self.close_armed;self.close_armed=None
            if not arm or arm[0]!=expected or not .25<=time.monotonic()-arm[1]<=3.2:
                return {**before,"reason":"REFUSED"}
        else:self.close_armed=None
        if action in ("frame","pin"):
            try:
                geometry=self.pane_geometry(expected)
                pane=self.client_pane
                if not geometry:return {**before,"reason":"REFUSED"}
                if action=="pin":
                    if pane not in geometry or not geometry[pane]["floating"]:
                        return {**before,"reason":"REFUSED"}
                    self.command("toggle-pane-pinned")
                    after=self.verified_state(lambda readback:readback["active"]==expected)
                    # No native pinned flag is exposed by current Zellij:
                    # command acknowledgement is not observed pin state.
                    return {**after,"reason":"ACKNOWLEDGED"} if after["available"] else after
                self.command("toggle-pane-frames")
                def changed(after):
                    if after["active"]!=expected:return False
                    actual=self.pane_geometry(expected)
                    return actual.keys()==geometry.keys() and actual!=geometry
                return self.verified_state(changed)
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
                return empty("OUTCOME UNKNOWN")
        commands={"new":("new-tab",),"full":("toggle-fullscreen",),
                  "float":(("toggle-floating-panes",)),
                  "sync":("toggle-active-sync-tab",),
                  "close":("close-tab-by-id",str(expected))}
        if action not in commands or (action=="close" and len(ids)<2) or (action=="full" and before["panes"]<2):
            return {**before,"reason":"REFUSED"}
        try: self.command(*commands[action])
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError):
            return empty("OUTCOME UNKNOWN")
        def changed(after):
            now={r["id"] for r in after["tabs"]}
            return ((action=="new" and ids<now and len(now)==len(ids)+1 and after["active"] in now-ids)
                    or (action=="close" and now==ids-{expected})
                    or (action=="full" and after["active"]==expected and after["fullscreen"]!=before["fullscreen"])
                    or (action=="float" and after["active"]==expected and after["floating"]!=before["floating"])
                    or (action=="sync" and after["active"]==expected and after["sync"]!=before["sync"]))
        return self.verified_state(changed)
