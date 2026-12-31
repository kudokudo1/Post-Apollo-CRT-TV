import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("policy", Path(__file__).parents[1] / "bin/crt-daily-policy.py")
policy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(policy)
T = "0123456789abcdef"

class DailyPolicy(unittest.TestCase):
    def test_client_scope_preserves_daily_settings(self):
        inherited = {"HOME":"/home/test", "SHELL":"/usr/bin/zsh", "XDG_CONFIG_HOME":"/real/config",
                     "XDG_DATA_HOME":"/real/data", "ZELLIJ_SOCKET_DIR":"/real/sockets",
                     "ZELLIJ_CONFIG_DIR":"/real/zellij", "ZELLIJ_SESSION_NAME":"other",
                     "ZELLIJ_PANE_ID":"8", "KITTY_LISTEN_ON":"unix:other", "PATH":"/usr/bin"}
        env = policy.daily_environment(inherited,T,"/tmp/native-proof")
        for key in ("HOME","SHELL","XDG_CONFIG_HOME","XDG_DATA_HOME","ZELLIJ_SOCKET_DIR","ZELLIJ_CONFIG_DIR","PATH"):
            self.assertEqual(env[key], inherited[key])
        for key in ("ZELLIJ_SESSION_NAME","ZELLIJ_PANE_ID","KITTY_LISTEN_ON"):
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

if __name__=="__main__":unittest.main()
