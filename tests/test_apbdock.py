"""Run the same apbdock module as an installed entry point and as a standalone script."""

import json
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


@pytest.fixture
def update_docker(host: Path, monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Record the Docker calls, with a new candidate and an older current image."""
    calls: list[list[str]] = []
    monkeypatch.setattr(sys, "argv", ["apbdock", "update"])
    monkeypatch.setenv("STUDIO_HOST_ROOT", str(host))

    def run(command: list[str], check: bool) -> None:
        assert check
        calls.append(command)
        if command[1] == os.getenv("TEST_FAIL_DOCKER"):
            raise subprocess.CalledProcessError(42, command)
        if command[1] == "run":
            mount = command[command.index("-v") + 1]
            settings = Path(mount.removesuffix(":/data")) / "config/apb-studio/settings.json"
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text("{}")

    def output(command: list[str], text: bool = False) -> str:
        calls.append(command)
        if command[2] == "ls":
            assert text
            return os.getenv("TEST_CURRENT_IMAGE", "sha256:old") + "\n"
        assert command[2] == "inspect"
        labels = {
            "org.opencontainers.image.revision": "a" * 40,
            "io.anndata-omics-bridge.revision.apb_studio": os.getenv("TEST_REVISION", "a" * 40),
        }
        return json.dumps([{"Id": "sha256:new", "Config": {"Labels": labels}}])

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(subprocess, "check_output", output)
    return calls


@pytest.mark.parametrize("current", ["", "sha256:new"])
def test_init_installs_into_fresh_folder_and_saves_it(
    update_docker: list[list[str]], current: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STUDIO_HOST_ROOT")
    monkeypatch.setenv("TEST_CURRENT_IMAGE", current)
    monkeypatch.chdir(tmp_path)
    config = tmp_path / ".config/apb-studio/host-root"
    config.unlink()
    root = tmp_path.resolve() / "fresh data"
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", "fresh data"])
    apbdock.main()
    assert config.read_text().strip() == str(root)
    assert update_docker[0] == ["docker", "pull", "ghcr.io/anndata-omics-bridge/apb-studio:latest"]
    assert update_docker[-2][-4:] == [f"{root}:/data", "sha256:new", "studio-host", "install"]
    assert update_docker[-1] == ["docker", "tag", "sha256:new", "apb-studio:current"]
    assert f"{root}:/data" in apbdock.build_container_cmd(["corpus", "workflows"], tty=False)


def test_init_failure_keeps_previous_folder(
    update_docker: list[list[str]], host: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("STUDIO_HOST_ROOT")
    monkeypatch.setenv("TEST_FAIL_DOCKER", "run")
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", str(host.parent / "new")])
    with pytest.raises(SystemExit) as exc:
        apbdock.main()
    assert exc.value.code == 42
    assert update_docker[-1][1] == "run"
    assert f"{host}:/data" in apbdock.build_container_cmd(["corpus", "workflows"], tty=False)


def test_init_checks_destination_before_pull(
    update_docker: list[list[str]], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", str(tmp_path)])
    with pytest.raises(SystemExit, match="STUDIO_HOST_ROOT"):
        apbdock.main()
    monkeypatch.delenv("STUDIO_HOST_ROOT")
    with pytest.raises(SystemExit, match="empty folder"):
        apbdock.main()
    existing = tmp_path / "existing.txt"
    existing.write_text("keep")
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", str(existing)])
    with pytest.raises(SystemExit, match="existing.txt"):
        apbdock.main()
    assert existing.read_text() == "keep"
    assert update_docker == []


@pytest.mark.parametrize("args", [[], [""], ["one", "two"]])
def test_init_usage(
    update_docker: list[list[str]], args: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", "--help"])
    apbdock.main()
    monkeypatch.setattr(sys, "argv", ["apbdock", "init", *args])
    with pytest.raises(SystemExit, match="init FOLDER"):
        apbdock.main()
    assert update_docker == []


@pytest.mark.parametrize("argument", ["update", "--update"])
def test_update_activates_only_the_inspected_image(
    update_docker: list[list[str]], argument: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["apbdock", argument])
    apbdock.main()
    latest = "ghcr.io/anndata-omics-bridge/apb-studio:latest"
    assert update_docker == [
        ["docker", "pull", latest],
        ["docker", "image", "inspect", latest],
        ["docker", "image", "ls", "--quiet", "--no-trunc", "apb-studio:current"],
        apbdock.build_container_cmd(["studio-host", "install"], tty=False, image="sha256:new"),
        ["docker", "tag", "sha256:new", "apb-studio:current"],
    ]


def test_update_skips_reinstall_when_current(
    update_docker: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_CURRENT_IMAGE", "sha256:new")
    apbdock.main()
    assert [call[1] for call in update_docker] == ["pull", "image", "image"]


def test_update_rejects_inconsistent_revisions(
    update_docker: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_REVISION", "b" * 40)
    with pytest.raises(SystemExit, match="inconsistent"):
        apbdock.main()
    assert [call[1] for call in update_docker] == ["pull", "image"]


@pytest.mark.parametrize("failure", ["pull", "run"])
def test_update_failure_keeps_current_tag(
    update_docker: list[list[str]], failure: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_FAIL_DOCKER", failure)
    with pytest.raises(SystemExit) as exc:
        apbdock.main()
    assert exc.value.code == 42
    assert update_docker[-1][1] == failure
    assert not any(call[1] == "tag" for call in update_docker)


def test_update_help_and_bad_arguments_do_not_pull(
    update_docker: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sys, "argv", ["apbdock", "update", "--help"])
    apbdock.main()
    monkeypatch.setattr(sys, "argv", ["apbdock", "update", "unexpected"])
    with pytest.raises(SystemExit, match="Usage"):
        apbdock.main()
    assert update_docker == []
