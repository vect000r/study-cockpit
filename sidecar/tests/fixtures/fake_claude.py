import json
import os
import stat
import subprocess
import sys
import time
from pathlib import Path

arguments = sys.argv[1:]
out = Path(os.environ["FAKE_CLAUDE_OUT"])
mode = os.environ.get("FAKE_CLAUDE_MODE", "replay")

if "--version" in arguments:
    print("9.9.9")
    sys.exit(0)
if "--help" in arguments:
    sys.exit(int(os.environ.get("FAKE_CLAUDE_HELP_EXIT", "0")))

config = Path(arguments[arguments.index("--mcp-config") + 1])
record = {
    "argv": arguments,
    "stdin": sys.stdin.read(),
    "env": dict(os.environ),
    "cwd_entries": os.listdir(os.getcwd()),
    "config": json.loads(config.read_text(encoding="utf-8")),
    "config_mode": stat.S_IMODE(config.stat().st_mode),
    "config_path": str(config),
}
(out / "record.json").write_text(json.dumps(record), encoding="utf-8")

if mode == "fail":
    sys.stderr.write("boom")
    sys.exit(3)
if mode == "hang":
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
    (out / "child.pid").write_text(str(child.pid), encoding="utf-8")
    print(
        '{"type":"stream_event","event":{"type":"content_block_delta",'
        '"delta":{"type":"text_delta","text":"hi"}}}',
        flush=True,
    )
    time.sleep(600)
for line in Path(os.environ["FAKE_CLAUDE_FIXTURE"]).read_text(encoding="utf-8").splitlines():
    print(line, flush=True)
