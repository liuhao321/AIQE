from pathlib import Path
import shutil

def prepare_tool_path():
    root = Path(__file__).resolve().parents[2]
    scripts = root / ".venv" / ("Scripts" if __import__("os").name == "nt" else "bin")
    import os
    if scripts.exists() and str(scripts) not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = str(scripts) + os.pathsep + os.environ.get("PATH", "")
    return root

def mitmproxy_record_skill(): return "aiqe-api-record"

def test_runner_cmd():
    return shutil.which("aiqe-test-runner") or "aiqe-test-runner"
