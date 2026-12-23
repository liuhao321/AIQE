"""Review tracked paths and staged blobs without printing secret values."""
import re
import subprocess
from pathlib import PurePosixPath

def git(*args):
    return subprocess.check_output(["git", *args])

secret = re.compile(rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|gh[pousr]_[a-zA-Z0-9]{36,}|github_pat_[\w]{40,}|AKIA[A-Z0-9]{16}|sk-(?:proj-)?[a-zA-Z0-9_-]{32,}")
blocked = {".venv", "node_modules", "workspace", "workspaces", ".tmp", "__pycache__", ".aiqe_data"}
failed = []
entries = git("ls-files", "-s", "-z").split(b"\0")
blobs = subprocess.Popen(["git", "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
for raw in entries:
    if not raw:
        continue
    meta, name = raw.split(b"\t", 1)
    path = name.decode()
    blobs.stdin.write(meta.split()[1] + b"\n")
    blobs.stdin.flush()
    size = int(blobs.stdout.readline().split()[-1])
    data = blobs.stdout.read(size + 1)
    p = PurePosixPath(path.lower())
    if (blocked.intersection(p.parts) or (p.name.startswith(".env") and p.name != ".env.example")
        or p.suffix in {".har", ".log", ".key", ".pem", ".pfx", ".db", ".zip", ".sqlite", ".dump"}
        or p.name in {"storagestate.json", "cookies.json", "auth.json"}
        or secret.search(data)):
        failed.append(path)
blobs.stdin.close()
if blobs.wait():
    raise SystemExit("Cannot read staged files")
if failed:
    raise SystemExit("Review before publishing:\n" + "\n".join(failed))
print("Tracked-file checks passed")
