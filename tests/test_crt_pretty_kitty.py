import importlib.util
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"bin"))
import crt_pretty_kitty as shader

spec=importlib.util.spec_from_file_location("daily",Path(__file__).parents[1]/"bin/crt-daily-policy.py")
daily=importlib.util.module_from_spec(spec);spec.loader.exec_module(daily)

class TestShader(unittest.TestCase):
    def make_root(self,p):
        p.mkdir()
        d=p/"shaders";d.mkdir()
        (d/"metapollo-crt.pipeline").write_text(
            "startgroup\n shaders crt metapollo-glass\nendgroup\n"
            "startgroup\n shaders metapollo-hum-signal-reflection\nendgroup\n")
        (d/"metapollo-glass.slang").write_text("fixture")
        (d/"metapollo-hum-signal-reflection.slang").write_text("fixture")
        return d

    def test_actual_root_precedence_and_complete_passes(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);x=d/"config";x.mkdir()
            ordinary=x/"kitty";src=self.make_root(ordinary)
            env={"HOME":str(d),"XDG_CONFIG_HOME":str(x)}
            self.assertEqual(shader.source_roots(env)[0],ordinary)
            self.assertEqual(shader.canonical_pipeline(ordinary),src/"metapollo-crt.pipeline")
            (src/"metapollo-glass.slang").unlink()
            self.assertIsNone(shader.canonical_pipeline(ordinary))

    def test_shader_argv_and_fallback(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);p=d/"Pretty Kitty";src=self.make_root(p)
            with patch.object(shader,"runtime_candidates",return_value=["/old/kitty","/capable/kitty"]),                  patch.object(shader,"supports_pipeline",side_effect=[False,True]):
                b,a,notice=shader.select_kitty({}, {},pretty_root=str(p),required=True)
                self.assertEqual(b,"/capable/kitty")
                self.assertEqual(a,("-o","custom_shaders="+shlex.quote(str(src/"metapollo-crt.pipeline"))))
                # Existing explicit daily session/reattach and geometry are
                # unchanged; only these scoped arguments reach Kitty.
                t="0123456789abcdef";name,again=daily.daily_session(t)
                argv=daily.terminal_argv(b,"/usr/bin/zellij",t,name,again,1120,550,"/tmp/watch.py",a)
                self.assertEqual(argv[-5:-3],list(a))
                self.assertEqual(argv[-3:],["/usr/bin/zellij","--session",name])
                self.assertNotIn("--config",argv)
            with patch.object(shader,"runtime_candidates",return_value=["/old/kitty"]),                  patch.object(shader,"supports_pipeline",return_value=False) as capability:
                self.assertEqual(shader.select_kitty({}, {},pretty_root=str(p))[1],())
                self.assertRaises(RuntimeError,shader.select_kitty,{}, {},pretty_root=str(p),required=True)
                capability.reset_mock()
                self.assertEqual(shader.select_kitty({}, {},disabled=True)[1],())
                capability.assert_not_called()

    def test_optional_real_parser_and_compiler(self):
        binary=os.environ.get("PA_TEST_KITTY_BINARY")
        root=os.environ.get("PA_TEST_PRETTY_KITTY_ROOT")
        if not binary or not root:self.skipTest("real external runtime/source not configured")
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            env=os.environ.copy()
            for k,n in (("HOME","home"),("XDG_CONFIG_HOME","config"),("XDG_DATA_HOME","data"),("XDG_CACHE_HOME","cache")):
                p=d/n;p.mkdir();env[k]=str(p)
            b,a,_=shader.select_kitty(os.environ,env,binary=binary,pretty_root=root,required=True)
            self.assertTrue(shader.compile_pipeline(b,a,env))

if __name__=="__main__":unittest.main()
