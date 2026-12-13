#!/usr/bin/env python3
"""Run a Studio command in the deployed Docker image.

Usage: apbdock COMMAND [ARGUMENTS...]

    apbdock update
    apbdock corpus workflows
    apbdock fixture download routine
    apbdock fixture download all
    apbdock corpus run routine convert --strict
    apbdock stage

Use update (or --update) to install the latest published image without running jobs.
Use stage to run all published site jobs.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

REPOSITORY = "anndata-omics-bridge/apb-studio"
REGISTRY_IMAGE = f"ghcr.io/{REPOSITORY}"
CURRENT = "apb-studio:current"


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


def build_container_cmd(arguments: list[str], tty: bool, image: str = CURRENT) -> list[str]:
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
        image,
        *arguments,
    ])
    return command


def _update_image() -> None:
    """Use the inspected image ID for both installation and activation."""
    latest = f"{REGISTRY_IMAGE}:latest"
    subprocess.run(["docker", "pull", latest], check=True)
    image = json.loads(subprocess.check_output(["docker", "image", "inspect", latest]))[0]
    labels = image["Config"].get("Labels") or {}
    revision = labels.get("org.opencontainers.image.revision", "")
    if not re.fullmatch(r"[0-9a-f]{40}", revision) or (
        revision != labels.get("io.anndata-omics-bridge.revision.apb_studio")
    ):
        raise SystemExit("Missing or inconsistent Studio image revisions. Update stopped.")

    image_id = image["Id"]
    current = subprocess.check_output(
        ["docker", "image", "ls", "--quiet", "--no-trunc", CURRENT], text=True
    ).strip()
    if current == image_id:
        print(f"{CURRENT} is up to date (Studio {revision}).")
        return

    print(f"Installing {image_id} (Studio {revision}).", flush=True)
    install = build_container_cmd(["studio-host", "install"], tty=False, image=image_id)
    subprocess.run(install, check=True)
    subprocess.run(["docker", "tag", image_id, CURRENT], check=True)
    print(f"Updated {CURRENT} to Studio {revision}.")


def main() -> None:
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in ("-h", "--help"):
        print(__doc__)
        return
    if arguments[0] in ("update", "--update"):
        if arguments[1:] in (["-h"], ["--help"]):
            print("apbdock update pulls the latest published image and refreshes the site files.")
            return
        if len(arguments) != 1:
            raise SystemExit("Usage: apbdock update")
        try:
            _update_image()
        except subprocess.CalledProcessError as error:
            raise SystemExit(error.returncode) from error
        return
    tty = sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()
    os.execvp("docker", build_container_cmd(arguments, tty))


if __name__ == "__main__":
    main()
