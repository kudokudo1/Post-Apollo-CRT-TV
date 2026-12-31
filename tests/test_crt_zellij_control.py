import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bin"))
import crt_zellij_control as control

def row(tab_id,position,active=False):
    return {"tab_id":tab_id,"position":position,"active":active,
            "selectable_tiled_panes_count":2,"selectable_floating_panes_count":1,
            "is_fullscreen_active":False,"is_sync_panes_active":False,
            "are_floating_panes_visible":False,"name":"PRIVATE_NAME",
            "pane_command":"PRIVATE_COMMAND","pane_cwd":"PRIVATE_PATH"}

class Fake(control.PrivateZellij):
    def __init__(self):
        self.rows=[row(12,0,True),row(29,1)]
        self.calls=[]
    def command(self,*args):
        self.calls.append(args)
        if args[0]=="list-tabs":return json.dumps(self.rows).encode()
        if args[0]=="go-to-tab-by-id":
            for t in self.rows:t["active"]=t["tab_id"]==int(args[1])
            return b""
        raise AssertionError("Unexpected command")

class Tests(unittest.TestCase):
    def test_projection(self):
        value=control.snapshot([row(29,1),row(12,0,True)])
        self.assertEqual(value["tabs"],[{"id":12,"number":1},{"id":29,"number":2}])
        self.assertEqual(value["active"],12)
        self.assertEqual(value["panes"],3)
        self.assertNotIn("PRIVATE",json.dumps(value))
        for bad in ([], [row(12,0)], [row(12,0,True),row(12,1)], [row(12,1,True)],
                    [row(12,0,True),row(29,1,True)], [row(True,0,True)]):
            with self.assertRaises(ValueError):control.snapshot(bad)

    def test_exact_stale_and_unknown(self):
        f=Fake()
        self.assertEqual(f.select(29,29)["reason"],"STALE")
        self.assertEqual(f.select(99,12)["reason"],"STALE")
        self.assertEqual(f.select(12,12)["active"],12)
        self.assertFalse(any(c[0]!="list-tabs" for c in f.calls))
        self.assertEqual(f.select(29,12)["active"],29)
        self.assertEqual(f.calls.count(("go-to-tab-by-id","29")),1)
        self.assertEqual(f.select(29,12)["reason"],"STALE")
        self.assertEqual(f.calls.count(("go-to-tab-by-id","29")),1)
        with patch.object(f,"command",side_effect=[json.dumps(f.rows).encode(),TimeoutError()]):
            self.assertEqual(f.select(12,29)["reason"],"OUTCOME UNKNOWN")

    def test_exact_socket_no_replacement(self):
        class Terminal:
            def poll(self):return None
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            zs=root/"zs";zs.mkdir(mode=0o700)
            version=zs/"0.45.0";version.mkdir(mode=0o700)
            endpoint=version/"crt-example"
            original=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            other=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
            try:
                original.bind(str(endpoint))
                f=control.PrivateZellij("/abs/zellij","crt-example",{"ZELLIJ_SOCKET_DIR":str(zs)},root,root,Terminal())
                with patch.object(control,"bounded_command",return_value=json.dumps([row(12,0,True)]).encode()) as cli:
                    self.assertTrue(f.state()["available"])
                    self.assertEqual(cli.call_args.args[0],["/abs/zellij","--session","crt-example","action","list-tabs","--state","--panes","--json"])
                    endpoint.rename(version/"old")
                    other.bind(str(endpoint))
                    self.assertFalse(f.state()["available"])
                    self.assertEqual(cli.call_count,1)
            finally:
                original.close();other.close()

    def test_output_bound(self):
        with self.assertRaises(ValueError):
            control.bounded_command([sys.executable,"-c","print('x'*200000)"],os.environ,Path.cwd())

if __name__=="__main__":unittest.main()
