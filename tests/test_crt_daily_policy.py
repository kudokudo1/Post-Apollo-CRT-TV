import importlib.util
from pathlib import Path
import unittest
import tempfile
import os
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("policy", Path(__file__).parents[1] / "bin/crt-daily-policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
T = "0123456789abcdef"

class DailyPolicy(unittest.TestCase):
    def test_client_scope_preserves_daily_settings(self):
        inherited = {"HOME":"/home/test", "SHELL":"/usr/bin/zsh", "XDG_CONFIG_HOME":"/real/config",
                     "XDG_DATA_HOME":"/real/data", "ZELLIJ_SOCKET_DIR":"/real/sockets",
                     "ZELLIJ_CONFIG_DIR":"/real/zellij", "ZELLIJ_SESSION_NAME":"other",
                     "ZELLIJ_PANE_ID":"8", "KITTY_LISTEN_ON":"unix:other", "XDG_ACTIVATION_TOKEN":"other", "DESKTOP_STARTUP_ID":"other", "PATH":"/usr/bin"}
        env = policy.daily_environment(inherited,T,"/tmp/native-proof")
        for key in ("HOME","SHELL","XDG_CONFIG_HOME","XDG_DATA_HOME","ZELLIJ_SOCKET_DIR","ZELLIJ_CONFIG_DIR","PATH"):
            self.assertEqual(env[key], inherited[key])
        for key in ("ZELLIJ_SESSION_NAME","ZELLIJ_PANE_ID","KITTY_LISTEN_ON","XDG_ACTIVATION_TOKEN","DESKTOP_STARTUP_ID"):
            self.assertNotIn(key, env)
        self.assertEqual(env["PA_CRT_PILOT_TOKEN"],T)
        self.assertEqual(inherited["ZELLIJ_SESSION_NAME"],"other")

    def test_normal_kitty_and_no_silent_reattach(self):
        name, again = policy.daily_session(T)
        argv = policy.terminal_argv("/usr/bin/kitty","/usr/bin/zellij",T,name,again,1120,550,"/tmp/watcher.py")
        self.assertNotIn("--config",argv)
        self.assertNotIn("NONE",argv)
        self.assertEqual(argv[-3:],["/usr/bin/zellij","--session",name])
        current, again=policy.daily_session("abcdef0123456789",name)
        argv=policy.terminal_argv("/usr/bin/kitty","/usr/bin/zellij",T,current,again,1120,550,"/tmp/watcher.py")
        self.assertEqual(argv[-3:],["/usr/bin/zellij","attach",name])
        self.assertNotIn("--create",argv)
        with self.assertRaises(ValueError):policy.daily_session(T,"main")
        with self.assertRaises(ValueError):policy.daily_session("bad")

    def test_exact_aperture_before_exec(self):
        with tempfile.TemporaryDirectory() as root:
            receipt=Path(root)/"kitty-aperture-admitted"
            receipt.write_text(T)
            receipt.chmod(0o600)
            with patch.dict(os.environ,{"PA_CRT_GEOMETRY_STATE":root,"PA_CRT_PILOT_TOKEN":T}), patch.object(os,"execv",side_effect=SystemExit(0)) as execute:
                with self.assertRaises(SystemExit):
                    policy.wait_aperture(T,"/usr/bin/zellij",["--session","post-apollo-crt-"+T])
                execute.assert_called_once_with("/usr/bin/zellij",["/usr/bin/zellij","--session","post-apollo-crt-"+T])
                execute.reset_mock()
                receipt.write_text("f"*16)
                with self.assertRaises(RuntimeError):
                    policy.wait_aperture(T,"/usr/bin/zellij",["--session","post-apollo-crt-"+T])
                execute.assert_not_called()

if __name__=="__main__":unittest.main()
