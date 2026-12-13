"""studio-host: the shell line run on the Docker host and the host folder ``install`` writes."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from apb_studio.host import cli


def test_docker_run_mounts_the_host_folder_and_quotes_arguments(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")

    line = cli._docker_run("apb-studio:current", ["corpus", "run", "routine", "a b"])

    assert line == (
        'docker run --rm --init --user "$(id -u):$(id -g)" '
        "-v /srv/studio:/data apb-studio:current corpus run routine 'a b'"
    )
    assert cli._ssh("docker load") == ["ssh", "user@docker-host", "docker load"]


def test_host_commands_need_the_host_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("STUDIO_HOST", raising=False)

    with pytest.raises(SystemExit, match="Set STUDIO_HOST"):
        cli._ssh("docker load")


def test_image_tags_omit_untagged_images_and_empty_lines() -> None:
    listing = [sys.executable, "-c", "print('current\\n<none>\\n\\n20261201-000000')"]
    assert cli._tags(listing) == ["current", "20261201-000000"]


def test_deploy_builds_on_github_then_pulls_installs_and_tags_on_the_host(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The workflow run is found by its name; nothing is built here."""
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")
    monkeypatch.setenv("STUDIO_HOST_DOCKER_CONFIG", "/srv/docker")
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    calls: list[list[str]] = []
    lookups: list[list[str]] = []

    def output(command: list[str]) -> str:
        tag = calls[0][-1].removeprefix("tag=")
        if command[:3] == ["gh", "run", "list"]:
            lookups.append(command)
            listed = [{"databaseId": 41, "displayTitle": "image 20261201-000000"}]
            if len(lookups) > 1:
                listed.append({"databaseId": 42, "displayTitle": f"image {tag}"})
            return json.dumps(listed)
        return f"{tag}\n20261201-000000\n"

    monkeypatch.setattr(cli, "_run", calls.append)
    monkeypatch.setattr(cli, "_output", output)

    cli.deploy()

    tag = calls[0][-1].removeprefix("tag=")
    image = f"ghcr.io/anndata-omics-bridge/apb-studio:{tag}"
    repository = "anndata-omics-bridge/apb-studio"
    install = cli._docker_run(image, ["studio-host", "install"])
    assert len(lookups) == 2
    assert calls == [
        ["gh", "workflow", "run", "image.yml", "-R", repository, "-f", f"tag={tag}"],
        ["gh", "run", "watch", "42", "-R", repository, "--exit-status"],
        ["ssh", "user@docker-host", f"DOCKER_CONFIG=/srv/docker docker pull {image}"],
        ["ssh", "user@docker-host", f"mkdir -p /srv/studio && {install}"],
        ["ssh", "user@docker-host", f"docker tag {image} apb-studio:current"],
        [
            "ssh",
            "user@docker-host",
            "docker image rm ghcr.io/anndata-omics-bridge/apb-studio:20261201-000000",
        ],
    ]


def test_deploy_stops_when_github_never_lists_the_run(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")
    monkeypatch.setenv("STUDIO_HOST_DOCKER_CONFIG", "/srv/docker")
    monkeypatch.setattr(cli.time, "sleep", lambda _seconds: None)
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", calls.append)
    monkeypatch.setattr(cli, "_output", lambda _command: "[]")

    with pytest.raises(SystemExit, match="no image.yml run named"):
        cli.deploy()

    assert [call[:3] for call in calls] == [["gh", "workflow", "run"]], "nothing reaches the host"


def test_deploy_needs_the_host_docker_login_before_it_builds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")
    monkeypatch.delenv("STUDIO_HOST_DOCKER_CONFIG", raising=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", calls.append)

    with pytest.raises(SystemExit, match="Set STUDIO_HOST_DOCKER_CONFIG"):
        cli.deploy()

    assert calls == []


def test_install_replaces_deployed_files_and_keeps_runs_and_fixtures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "source"
    for name in ("corpuses", "workflow_tables"):
        (source / name).mkdir(parents=True)
        (source / name / "new.csv").write_text("dataset,note\n")
    viewer = tmp_path / "web"
    viewer.mkdir()
    (viewer / "index.html").write_text("<html></html>")
    fixture_viewer = tmp_path / "fixture_web"
    fixture_viewer.mkdir()
    (fixture_viewer / "index.html").write_text("<html></html>")
    root = tmp_path / "data"
    for name in ("viewer", "fixture_viewer"):
        (root / name).mkdir(parents=True)
        (root / name / "stale.js").write_text("")
    (root / "apb_outputs").mkdir()
    (root / "apb_outputs" / "index.json").write_text("{}")
    monkeypatch.setattr(cli, "CONTAINER_ROOT", root)
    monkeypatch.setattr(cli, "SOURCE", source)
    monkeypatch.setattr(cli, "VIEWER_WEB_ROOT", viewer)
    monkeypatch.setattr(cli, "FIXTURE_VIEWER_WEB_ROOT", fixture_viewer)

    cli.install()

    assert sorted(path.name for path in (root / "viewer").iterdir()) == ["index.html"]
    assert sorted(path.name for path in (root / "fixture_viewer").iterdir()) == [
        "config",
        "index.html",
    ]
    assert sorted(path.name for path in (root / "fixture_viewer" / "config").iterdir()) == [
        "proteobench.toml",
        "zenodo.toml",
    ]
    assert (root / "corpuses" / "new.csv").is_file()
    assert (root / "workflow_tables" / "new.csv").is_file()
    assert (root / "apb_outputs" / "index.json").read_text() == "{}"
    assert (root / "test_data_download").is_dir()
    settings = json.loads((root / "config" / "apb-studio" / "settings.json").read_text())
    assert settings["test_data_root"] == str(root / "test_data_download")
    assert settings["output_root"] == str(root / "apb_outputs")


def test_stage_from_workstation_starts_one_container(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APB_STUDIO_IN_IMAGE", raising=False)
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", calls.append)

    cli.stage()

    assert calls == [cli._ssh(cli._docker_run(cli.CURRENT, ["studio-host", "stage"]))]


def test_exec_in_image_runs_the_command_directly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APB_STUDIO_IN_IMAGE", "1")
    monkeypatch.delenv("STUDIO_HOST", raising=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", calls.append)
    command = ["corpus", "run", "routine", "convert", "--output-root", "/data/a b"]

    cli.exec_(command)

    assert calls == [command]


def test_stage_downloads_each_corpus_once_then_runs_every_site_run_strictly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APB_STUDIO_IN_IMAGE", "1")
    monkeypatch.delenv("STUDIO_HOST", raising=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(cli, "_run", calls.append)

    cli.stage()

    corpora = list(dict.fromkeys(run[0] for run in cli.SITE_RUNS))
    assert calls[: len(corpora)] == [["fixture", "download", corpus] for corpus in corpora]
    assert sorted(calls[len(corpora) :]) == sorted(
        ["corpus", "run", *run, "--cores", cli.STAGE_CORES, "--strict"] for run in cli.SITE_RUNS
    )


def test_stage_runs_every_site_run_even_when_one_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APB_STUDIO_IN_IMAGE", "1")
    calls: list[list[str]] = []

    def run(arguments: list[str]) -> None:
        calls.append(arguments)
        if arguments[:4] == ["corpus", "run", "routine", "convert"]:
            raise subprocess.CalledProcessError(1, arguments)

    monkeypatch.setattr(cli, "_run", run)

    with pytest.raises(SystemExit, match="routine convert"):
        cli.stage()

    assert sum(call[:2] == ["corpus", "run"] for call in calls) == len(cli.SITE_RUNS)


def test_publish_replaces_each_viewer_bundle_and_adds_its_other_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The bundle folders are synchronised with deletion, the rest of the site without."""
    monkeypatch.setenv("STUDIO_HOST", "user@docker-host")
    monkeypatch.setenv("STUDIO_HOST_ROOT", "/srv/studio")
    calls: list[list[str]] = []

    def run(command: list[str]) -> None:
        calls.append(command)
        if command[1:2] == ["publish"]:
            site = Path(command[2])
            (site / "data").mkdir(parents=True)
            if command[0] == "catalog":
                (site / "results").mkdir()

    monkeypatch.setattr(cli, "_run", run)

    cli.publish()

    scratch = str(Path(calls[1][2]).parent)
    commands = [[part.replace(scratch, "<tmp>") for part in call] for call in calls]
    host = "user@docker-host:/srv/studio"
    assert commands == [
        ["ssh", "user@docker-host", "mkdir -p /srv/studio/catalog /srv/studio/rules"],
        ["catalog", "publish", "<tmp>/catalog"],
        ["rsync", "-a", "--delete", "<tmp>/catalog/data/", f"{host}/catalog/data/"],
        ["rsync", "-a", "--delete", "<tmp>/catalog/results/", f"{host}/catalog/results/"],
        ["rsync", "-a", "<tmp>/catalog/", f"{host}/catalog/"],
        ["rules", "publish", "<tmp>/rules"],
        ["rsync", "-a", "--delete", "<tmp>/rules/data/", f"{host}/rules/data/"],
        ["rsync", "-a", "<tmp>/rules/", f"{host}/rules/"],
        ["ssh", "user@docker-host", "chmod -R u=rwX,go=rX /srv/studio/catalog /srv/studio/rules"],
    ]
