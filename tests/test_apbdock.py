"""Run the same apbdock module as an installed entry point and as a standalone script."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from apb_studio.host import apbdock


@pytest.fixture
def host(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("STUDIO_HOST_ROOT", raising=False)
    root = tmp_path / "studio data"
    settings = root / "config/apb-studio/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text("{}")
    config = tmp_path / ".config/apb-studio/host-root"
    config.parent.mkdir(parents=True)
    config.write_text(f"{root}\n")
    return root


@pytest.mark.parametrize(
    ("requested", "forwarded"),
    [
        (["corpus", "workflows"], ["corpus", "workflows"]),
        (["corpus", "workflow", "--names"], ["corpus", "workflows", "--names"]),
        (["stage", "--help"], ["studio-host", "stage", "--help"]),
        (["fixture", "download", "all"], ["fixture", "download", "all"]),
        (["fixture", "download", "routine"], ["fixture", "download", "routine"]),
    ],
)
def test_apbdock_dispatch(
    host: Path, requested: list[str], forwarded: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(sys, "argv", ["apbdock", *requested])
    monkeypatch.setattr(os, "execvp", lambda exe, argv: calls.append((exe, argv)))
    apbdock.main()
    assert calls == [
        (
            "docker",
            [
                "docker",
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
                *forwarded,
            ],
        )
    ]


def test_uses_host_setting_and_tty(host: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_HOST_ROOT", str(host))
    args = ["corpus", "run", "routine", "convert", "--output-root", "/data/a b; $HOME"]
    cmd = apbdock.build_container_cmd(args, tty=True)
    assert "-t" in cmd
    assert cmd[-len(args) :] == args


def test_help_and_missing_host(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("STUDIO_HOST_ROOT", raising=False)
    monkeypatch.setattr(sys, "argv", ["apbdock", "--help"])
    apbdock.main()
    assert "apbdock corpus workflows" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="STUDIO_HOST_ROOT"):
        apbdock.build_container_cmd(["corpus", "workflows"], tty=False)
    monkeypatch.setenv("STUDIO_HOST_ROOT", str(tmp_path / "missing"))
    with pytest.raises(SystemExit, match="deployed Studio folder"):
        apbdock.build_container_cmd(["corpus", "workflows"], tty=False)


def test_standalone_preserves_streams_and_exit_status(host: Path) -> None:
    docker = host / "docker"
    docker.write_text("#!/bin/sh\ncat >&2\nexit 17\n")
    docker.chmod(0o755)
    result = subprocess.run(
        [sys.executable, "-I", apbdock.__file__, "corpus", "workflows"],
        env={**os.environ, "PATH": f"{host}{os.pathsep}{os.environ['PATH']}"},
        input="test\n",
        capture_output=True,
        text=True,
    )
    assert result.returncode == 17
    assert result.stderr == "test\n"
