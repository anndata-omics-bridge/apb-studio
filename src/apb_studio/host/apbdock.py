#!/usr/bin/env python3
"""Run a Studio command in the deployed Docker image.

Usage: apbdock COMMAND [ARGUMENTS...]

    apbdock corpus workflows
    apbdock fixture download routine
    apbdock fixture download all
    apbdock corpus run routine convert --strict
    apbdock stage

Run apbdock COMMAND --help for options. The stage shortcut runs all published site jobs.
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


def build_container_cmd(arguments: list[str], tty: bool) -> list[str]:
    """Keep command arguments intact, including paths with spaces and tool options."""
    if arguments[0] == "stage":
        arguments = ["studio-host", *arguments]
    elif arguments[:2] == ["corpus", "workflow"]:
        arguments = ["corpus", "workflows", *arguments[2:]]

    command = ["docker", "run", "--rm", "--init", "--pull=never", "-i"]
    if tty:
        command.append("-t")
    command.extend([
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{_host_root()}:/data",
        "apb-studio:current",
        *arguments,
    ])
    return command


def main() -> None:
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in ("-h", "--help"):
        print(__doc__)
        return
    tty = sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()
    os.execvp("docker", build_container_cmd(arguments, tty))


if __name__ == "__main__":
    main()
