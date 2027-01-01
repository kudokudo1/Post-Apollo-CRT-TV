"""Per-CRT-process Pretty Kitty selection. Never installs or edits a config."""
from pathlib import Path
import os
import shlex
import shutil
import stat
import subprocess

PIPELINE_NAME="metapollo-crt.pipeline"
MAX_PIPELINE_BYTES=256*1024
# Upstream's shipped CRT pass; all Pretty Kitty's metapollo-* passes must
# remain next to their original pipeline, not be copied into this repository.
KITTY_BUILTINS={"crt"}
PROBE=("import sys,shlex,shutil; from kitty.options.types import defaults; "
       "from kitty.config import load_config; from kitty.cli import parse_override; "
       "from kitty.constants import slangc; "
       "p=sys.argv[1]; o=load_config(overrides=[parse_override('custom_shaders='+shlex.quote(p))]); "
       "print('CRT_SHADER_OPTION_OK' if hasattr(defaults,'custom_shaders') and "
       "o.custom_shaders==(p,) and shutil.which(slangc()[0]) else 'CRT_SHADER_OPTION_MISSING')")
BUILD=("import sys; from kitty.shaders.slang import parse_pipeline,build_custom_shader_pipeline_glsl; "
       "v,f,m=build_custom_shader_pipeline_glsl(parse_pipeline(sys.argv[1])); "
       "print('CRT_SHADER_COMPILE_OK' if v and f and m else 'CRT_SHADER_COMPILE_FAILED')")

def source_roots(env, explicit=None):
    if explicit is not None:
        return [Path(explicit)]
    home=Path(env.get("HOME",""))
    roots=[]
    if env.get("KITTY_CONFIG_DIRECTORY"):
        roots.append(Path(env["KITTY_CONFIG_DIRECTORY"]))
    if env.get("XDG_CONFIG_HOME"):
        roots.append(Path(env["XDG_CONFIG_HOME"])/"kitty")
    if home.is_absolute():
        roots.append(home/".config/kitty")
    return roots

def canonical_pipeline(root):
    try:
        if not root.is_absolute():return None
        p=(root/"shaders"/PIPELINE_NAME).resolve(strict=True)
        s=p.stat()
        if p.name!=PIPELINE_NAME or not stat.S_ISREG(s.st_mode) or s.st_size>MAX_PIPELINE_BYTES:
            return None
        passes=[]
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("shaders "):
                names=shlex.split(line,comments=True)[1:]
                if not names:return None
                passes.extend(names)
        # Keep the actual Pretty Kitty family, not an invented fallback CRT.
        if "crt" not in passes or "metapollo-glass" not in passes or "metapollo-hum-signal-reflection" not in passes:
            return None
        for name in passes:
            if name in KITTY_BUILTINS:continue
            if not name.startswith("metapollo-") or "/" in name or ".." in name:
                return None
            source=p.parent/(name+".slang")
            if not source.is_file():return None
        return p
    except (OSError,UnicodeError,ValueError):
        return None

def runtime_candidates(env, explicit=None):
    if explicit is not None:
        p=Path(explicit)
        return [str(p)] if p.is_absolute() and p.is_file() and os.access(p,os.X_OK) else []
    candidates=[]
    on_path=shutil.which("kitty",path=env.get("PATH"))
    if on_path:candidates.append(str(Path(on_path).absolute()))
    home=Path(env.get("HOME",""))
    if home.is_absolute():
        portable=home/".local/kitty.app/bin/kitty"
        if portable.is_file() and os.access(portable,os.X_OK):
            candidates.append(str(portable))
    return list(dict.fromkeys(candidates))

def supports_pipeline(binary,pipeline,probe_env):
    # A version string alone can be a downstream build without this option.
    # Verify actual Kitty's option parser using no user config or GUI.
    env=dict(probe_env)
    env.pop("KITTY_CONFIG_DIRECTORY",None)
    try:
        q=subprocess.run([binary,"+runpy",PROBE,str(pipeline)],env=env,
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                         timeout=3,check=False)
        return q.returncode==0 and q.stdout.strip()==b"CRT_SHADER_OPTION_OK"
    except (OSError,subprocess.SubprocessError):
        return False

def select_kitty(env,probe_env,*,binary=None,pretty_root=None,disabled=False,required=False):
    candidates=runtime_candidates(env,binary)
    if not candidates:raise RuntimeError("Kitty executable is unavailable")
    if disabled:
        return candidates[0],(),"Pretty Kitty override disabled for this CRT launch"
    pipeline=next((p for root in source_roots(env,pretty_root) if (p:=canonical_pipeline(root))),None)
    if pipeline is not None:
        for candidate in candidates:
            if supports_pipeline(candidate,pipeline,probe_env):
                return candidate,("-o","custom_shaders="+shlex.quote(str(pipeline))),"Pretty Kitty pipeline configured for this CRT process"
        reason="no selected Kitty supports custom_shaders and its Slang compiler (requires Kitty 0.49 or newer)"
    else:
        reason="the original Pretty Kitty shaders/metapollo-crt.pipeline or one of its passes is unavailable"
    if required:
        raise RuntimeError("Pretty Kitty required, but "+reason)
    return candidates[0],(),"Pretty Kitty unavailable: "+reason+"; continuing with the original terminal settings"

def compile_pipeline(binary,pretty_args,probe_env):
    """Explicit operator check, not a recurring startup compile or rendering claim."""
    if len(pretty_args)!=2 or pretty_args[0]!="-o":return False
    setting=pretty_args[1]
    if not setting.startswith("custom_shaders="):return False
    parts=shlex.split(setting.split("=",1)[1])
    if len(parts)!=1:return False
    env=dict(probe_env)
    env.pop("KITTY_CONFIG_DIRECTORY",None)
    try:
        q=subprocess.run([binary,"+runpy",BUILD,parts[0]],env=env,
            stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=90,check=False)
        return q.returncode==0 and q.stdout.strip()==b"CRT_SHADER_COMPILE_OK"
    except (OSError,subprocess.SubprocessError):
        return False
