import json
import os
import sys
import time
from pathlib import Path

arguments = sys.argv[1:]
mode = os.environ.get("FAKE_GH_MODE", "ok")
log = os.environ.get("FAKE_GH_LOG")
if log:
    with Path(log).open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(arguments) + "\n")

if mode == "auth":
    sys.stderr.write("To get started with GitHub CLI, please run:  gh auth login\n")
    sys.exit(4)
if mode == "slow":
    time.sleep(30)
if mode == "garbage":
    print("not json")
    sys.exit(0)

MINE = [
    {
        "nameWithOwner": "me/zeta-notes",
        "description": "",
        "isPrivate": True,
        "isArchived": False,
        "updatedAt": "2026-03-01T00:00:00Z",
        "url": "https://github.com/me/zeta-notes",
    },
    {
        "nameWithOwner": "me/fizyka-lab",
        "description": "Labs",
        "isPrivate": False,
        "isArchived": True,
        "updatedAt": "2026-04-01T00:00:00Z",
        "url": "https://github.com/me/fizyka-lab",
    },
    {
        "nameWithOwner": "me/fizyka-projekt",
        "description": "Project",
        "isPrivate": True,
        "isArchived": False,
        "updatedAt": "2026-01-01T00:00:00Z",
        "url": "https://github.com/me/fizyka-projekt",
    },
    {
        "nameWithOwner": "me/alpha",
        "description": None,
        "isPrivate": False,
        "isArchived": False,
        "updatedAt": "2026-05-01T00:00:00Z",
        "url": "https://github.com/me/alpha",
    },
]

STATUS = {
    "": {"default_branch": "main", "html_url": "https://github.com/me/fizyka-projekt"},
    "commits": [
        {
            "sha": "abcdef0123456789",
            "commit": {
                "message": "Fix the plot\n\nlong body",
                "committer": {"date": "2026-04-02T10:00:00Z"},
            },
        }
    ],
    "issues": [{"number": 1}, {"number": 2, "pull_request": {}}, {"number": 3}],
    "pulls": [{"number": 2}],
    "actions/runs": {"workflow_runs": [{"conclusion": "success"}]},
}

if arguments[:2] == ["repo", "list"]:
    print(json.dumps(MINE))
elif arguments[0] == "api":
    tail = arguments[1].split("/", 3)[3] if arguments[1].count("/") >= 3 else ""
    print(json.dumps(STATUS[tail.split("?")[0]]))
else:
    sys.exit(2)
