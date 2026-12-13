"""Exercise the standalone host script with only the system Python and a fake Docker CLI."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

LAUNCHER = Path(__file__).parents[1] / "scripts/studio.py"


@pytest.fixture
def host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("STUDIO_HOST_ROOT", raising=False)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    docker = tmp_path / "docker"
    docker.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "print(json.dumps(sys.argv[1:]))\n"
        "print(sys.stdin.read(), file=sys.stderr, end='')\n"
        "sys.exit(17)\n"
    )
    docker.chmod(0o755)
    root = tmp_path / "studio data"
    settings = root / "config/apb-studio/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text("{}")
    return root


@pytest.mark.parametrize(
    "arguments",
    [
        ["corpus", "workflows"],
        ["fixture", "download", "--help"],
        ["corpus", "run", "routine", "convert", "--output-root", "/data/a b; $HOME"],
        ["studio-host", "stage"],
    ],
)
def test_studio_forwards_arguments_streams_and_exit_status(
    host: Path, arguments: list[str]
) -> None:
    config = Path.home() / ".config/apb-studio/host-root"
    config.parent.mkdir(parents=True)
    config.write_text(f"{host}\n")

    result = subprocess.run(
        [sys.executable, "-I", LAUNCHER, *arguments], input="test\n", capture_output=True, text=True
    )

    assert result.returncode == 17
    assert result.stderr == "test\n"
    assert json.loads(result.stdout) == [
        "run",
        "--rm",
        "--init",
        "--pull=never",
        "-i",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{host}:/data",
        "apb-studio:current",
        *arguments,
    ]


def test_studio_help_and_host_root(host: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def launch(*args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", LAUNCHER, *args], input="", capture_output=True, text=True
        )

    assert "studio corpus workflows" in launch("--help").stdout
    assert "STUDIO_HOST_ROOT" in launch("corpus", "workflows").stderr
    monkeypatch.setenv("STUDIO_HOST_ROOT", str(host / "missing"))
    assert "deployed Studio folder" in launch("corpus", "workflows").stderr
    monkeypatch.setenv("STUDIO_HOST_ROOT", str(host))
    assert f"{host}:/data" in json.loads(launch("corpus", "workflows").stdout)
