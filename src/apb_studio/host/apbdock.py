#!/usr/bin/env python3
"""Run a Studio command in the deployed Docker image.

Usage: apbdock COMMAND [ARGUMENTS...]

    apbdock init /srv/apb-studio
    apbdock update
    apbdock corpus workflows
    apbdock fixture download routine
    apbdock fixture download all
    apbdock corpus run routine convert --strict
    apbdock stage

Use init FOLDER once to install the image and remember the data folder.
Use update (or --update) to refresh it without running jobs.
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
SETTINGS = Path("config/apb-studio/settings.json")


def _root_file() -> Path:
    return Path.home() / ".config/apb-studio/host-root"


def _host_root() -> Path:
    root = os.environ.get("STUDIO_HOST_ROOT")
    if not root:
        config = _root_file()
        if not config.is_file():
            raise SystemExit("Run apbdock init FOLDER or set STUDIO_HOST_ROOT first.")
        root = config.read_text(encoding="utf-8").strip()
    folder = Path(root).expanduser()
    if not folder.is_absolute() or not (folder / SETTINGS).is_file():
        raise SystemExit(f"Expected an absolute path to a deployed Studio folder, got {root!r}")
    return folder


def build_container_cmd(
    arguments: list[str], tty: bool, image: str = CURRENT, root: Path | None = None
) -> list[str]:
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
        f"{root or _host_root()}:/data",
        image,
        *arguments,
    ])
    return command


def _update_image(root: Path) -> None:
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
    if current == image_id and (root / SETTINGS).is_file():
        print(f"{CURRENT} is up to date (Studio {revision}).")
        return

    print(f"Installing {image_id} (Studio {revision}).", flush=True)
    install = build_container_cmd(["studio-host", "install"], tty=False, image=image_id, root=root)
    subprocess.run(install, check=True)
    subprocess.run(["docker", "tag", image_id, CURRENT], check=True)
    print(f"Updated {CURRENT} to Studio {revision}.")


def _init(folder: str) -> None:
    """Initialize a fresh data directory or connect to an existing deployment."""
    root = Path(folder).expanduser().resolve()
    override = os.environ.get("STUDIO_HOST_ROOT")
    if override and Path(override).expanduser() != root:
        raise SystemExit("Unset STUDIO_HOST_ROOT before choosing a different data folder.")
    root.mkdir(parents=True, exist_ok=True)
    if not (root / SETTINGS).is_file() and any(root.iterdir()):
        raise SystemExit(f"Use an empty folder or an existing Studio deployment: {root}")
    _update_image(root)
    config = _root_file()
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(f"{root}\n", encoding="utf-8")
    print(f"Studio data folder: {root}")


def main() -> None:
    arguments = sys.argv[1:]
    if not arguments or arguments[0] in ("-h", "--help"):
        print(__doc__)
        return
    if arguments[0] in ("init", "update", "--update"):
        initialize = arguments[0] == "init"
        usage = "Usage: apbdock init FOLDER" if initialize else "Usage: apbdock update"
        if arguments[1:] in (["-h"], ["--help"]):
            print(usage)
            return
        if len(arguments) != (2 if initialize else 1) or (initialize and not arguments[1].strip()):
            raise SystemExit(usage)
        try:
            if initialize:
                _init(arguments[1])
            else:
                _update_image(_host_root())
        except subprocess.CalledProcessError as error:
            raise SystemExit(error.returncode) from error
        except OSError as error:
            raise SystemExit(str(error)) from error
        return
    tty = sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty()
    os.execvp("docker", build_container_cmd(arguments, tty))


if __name__ == "__main__":
    main()
