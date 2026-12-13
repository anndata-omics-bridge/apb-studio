#!/usr/bin/env python3
"""Run a Studio command in the deployed Docker image.

Usage: studio COMMAND [ARGUMENTS...]

    studio corpus workflows
    studio fixture download routine
    studio corpus run routine convert --strict
    studio studio-host stage

Use COMMAND --help for the command's own options.
"""

import os
import sys
from pathlib import Path


def _host_root() -> Path:
    root = os.environ.get("STUDIO_HOST_ROOT")
    if not root:
        config = Path.home() / ".config/apb-studio/host-root"
        if not config.is_file():
            raise SystemExit(f"Set STUDIO_HOST_ROOT or put the deployed folder's path in {config}")
        root = config.read_text(encoding="utf-8").strip()
    folder = Path(root).expanduser()
    if not folder.is_absolute() or not (folder / "config/apb-studio/settings.json").is_file():
        raise SystemExit(f"Expected an absolute path to a deployed Studio folder, got {root!r}")
    return folder


def main() -> None:
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in ("-h", "--help"):
        print(__doc__)
        return

    command = ["docker", "run", "--rm", "--init", "--pull=never", "-i"]
    if sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty():
        command.append("-t")
    command.extend([
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{_host_root()}:/data",
        "apb-studio:current",
        *arguments,
    ])
    os.execvp("docker", command)


if __name__ == "__main__":
    main()
