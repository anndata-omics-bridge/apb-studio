"""Studio on a Docker host: build the image on GitHub, pull it there, run Studio commands in it.

The host is configured outside Studio: ``STUDIO_HOST`` is its SSH destination (``user@host``
or an SSH alias), ``STUDIO_HOST_DOCKER_CONFIG`` the folder there holding the Docker login that
pulls the private image, and ``STUDIO_HOST_ROOT`` the folder there that holds everything, in the
workspace's layout: ``test_data_download/`` (the fixture store), ``apb_outputs/`` (runs),
``corpuses/``, ``workflow_tables/``, ``viewer/``, ``fixture_viewer/``, ``catalog/``, ``rules/``
and ``config/``. A file server serves ``viewer/``, ``fixture_viewer/``, ``catalog/``, ``rules/``,
``apb_outputs/``, ``corpuses/`` and the store where they are written. Each deploy replaces the
four viewers, corpus files and workflow tables and removes the previous image on the host; the
catalog and rules viewers are published from the bundles the image built.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from cyclopts import App, Parameter
from loguru import logger

from apb_studio.corpus.cli import VIEWER_WEB_ROOT
from apb_studio.corpus.discovery import workflow_tools
from apb_studio.corpus.tables import read_rows
from apb_studio.fixture_store import DOWNLOADED, DOWNLOADS_NAME
from apb_studio.fixture_viewer.server import WEB_ROOT as FIXTURE_VIEWER_WEB_ROOT
from apb_studio.host.apbdock import CURRENT, REGISTRY_IMAGE, REPOSITORY
from apb_studio.proteobench_config import PACKAGED as PROTEOBENCH_CONFIG
from apb_studio.settings import StudioSettings, save_settings
from apb_studio.zenodo_fixtures import PACKAGED as ZENODO_CONFIG

WORKFLOW = "image.yml"
RUN_LOOKUPS = 30
RUN_LOOKUP_SECONDS = 2
"""GitHub lists a dispatched run after a few seconds; ``deploy`` looks for it this often."""
CONTAINER_ROOT = Path("/data")
"""Where the host folder is mounted: the image's working directory, and ``XDG_CONFIG_HOME``
is its ``config/``, so Studio reads the settings ``install`` writes."""
SOURCE = Path("/src/apb_studio")
"""Studio's checkout inside the image, with the corpus files and workflow tables."""

SITE_RUNS: tuple[tuple[str, ...], ...] = (
    # conversion: routine in three formats, problems
    ("routine", "convert"),
    ("routine", "convert", "--format", "duckdb"),
    ("routine", "convert", "--format", "parquet"),
    ("problems", "convert"),
    # manuscript Figure 5 corpora; its timings come from one-core runs elsewhere
    ("proteobench_f3", "convert_peptidoform_ion"),
    ("proteobench_f3", "convert"),
    # apb-export targets, for their tools' users
    ("routine", "export_qfeatures"),
    ("routine", "export_msmu"),
    ("routine", "export_alphapepttools"),
    ("routine", "export_prolfqua"),
    ("routine", "export_proteopy"),
    ("routine", "export_qpx_pmultiqc"),
    # large inputs: one 11 GB DIA-NN report takes about half an hour per format
    ("large_inputs", "convert_no_param"),
    ("large_inputs", "convert_no_param", "--format", "duckdb"),
    ("large_inputs", "convert_no_param", "--format", "parquet"),
    # ProteoBench scoring and pMultiQC: the ProteoBench submissions of proteobench_f3
    ("proteobench", "proteobench_pmultiqc"),
)
"""Every run the public site shows, as ``corpus run`` arguments, each with ``--strict``."""
FULL_RUNS: tuple[tuple[str, ...], ...] = tuple(
    dict.fromkeys((
        ("routine", "convert"),
        ("routine_pb", "proteobench_run"),
        ("routine", "aggregate_medpolish"),
        ("routine", "aggregate"),
        ("routine", "export_prolfqua"),
        ("prolfquabenchmark", "prolfquabenchmark", "--format", "parquet"),
        ("proteobench", "proteobench_run"),
        ("proteobench", "proteobench"),
        ("proteobench", "proteobench_run_vendor"),
        ("proteobench", "proteobench_pmultiqc"),
        ("proteobench_plasma", "proteobench_plasma"),
        ("proteobench_plasma", "proteobench_plasma_run"),
        ("proteobench_entrapment", "proteobench_entrapment"),
        ("custom_entrapment", "proteobench_entrapment"),
        ("proteobench", "convert_peptidoform_ion"),
        ("problems", "proteobench_run"),
        ("problems", "aggregate_medpolish"),
        ("problems", "aggregate"),
        ("problems", "export_msmu"),
        ("problems", "export_prolfqua"),
        ("problems", "export_proteopy"),
        ("problems", "export_alphapepttools"),
        ("directlfq", "convert_no_param"),
        *SITE_RUNS,
        ("all", "convert"),
    ))
)
"""All compatible release checks, once per stable output path."""
STAGE_CORES = "20"
"""Parallel Snakemake jobs per site run; all site runs run at once, and the host has the
cores and memory for it."""

SITES = {
    "catalog": SOURCE.parent / "apb-catalog" / "build" / "apb-catalog-bundle",
    "rules": SOURCE.parent / "apb2" / "build" / "apb2-rules-bundle",
}
"""The viewers ``install`` publishes, each by the Studio command of its name into the host
folder of its name, from the bundle the image built where ``make bundle`` (apb-catalog) and
``make rules-bundle`` (apb2) write it; the catalog's test bundle lies beside its bundle."""

app = App(name="studio-host", help="Build, deploy and run APB Studio on a Docker host.")


def _setting(name: str) -> str:
    """A host setting from the environment; Studio itself names no host."""
    value = os.environ.get(name)
    if not value:
        raise SystemExit(
            f"Set {name}: STUDIO_HOST is the SSH destination, STUDIO_HOST_ROOT its folder, "
            "STUDIO_HOST_DOCKER_CONFIG the folder there holding its Docker login"
        )
    return value


def _ssh(command: str) -> list[str]:
    """``command`` as a shell line on the host."""
    return ["ssh", _setting("STUDIO_HOST"), command]


def _in_image() -> bool:
    """The Studio image sets this for commands running against the mounted data folder."""
    return os.environ.get("APB_STUDIO_IN_IMAGE") == "1"


def _docker_run(image: str, arguments: list[str]) -> str:
    """A shell line on the host running ``arguments`` in ``image`` as the logged-in user."""
    return " ".join([
        "docker run --rm --init",
        '--user "$(id -u):$(id -g)"',
        f"-v {shlex.quote(_setting('STUDIO_HOST_ROOT'))}:{CONTAINER_ROOT}",
        image,
        *(shlex.quote(argument) for argument in arguments),
    ])


def _run(command: list[str]) -> None:
    logger.info("{}", shlex.join(command))
    subprocess.run(command, check=True)


def _output(command: list[str]) -> str:
    """What ``command`` writes to standard output."""
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


def _tags(command: list[str]) -> list[str]:
    """The image tags that ``command`` lists, one per line."""
    return [tag for tag in _output(command).split() if tag and tag != "<none>"]


def _build_run(tag: str) -> str:
    """The id of the workflow run building ``tag``, found by its name once GitHub lists it."""
    name = f"image {tag}"
    listing = ["gh", "run", "list", "-R", REPOSITORY, "--workflow", WORKFLOW]
    for _ in range(RUN_LOOKUPS):
        for run in json.loads(_output([*listing, "--json", "databaseId,displayTitle"])):
            if run["displayTitle"] == name:
                return str(run["databaseId"])
        time.sleep(RUN_LOOKUP_SECONDS)
    raise SystemExit(f"GitHub lists no {WORKFLOW} run named {name!r}")


@app.command
def deploy() -> None:
    """Build the image on GitHub, pull it on the host, install viewer and settings, drop old images.

    The workflow builds the ``main`` commits of Studio and its siblings, so a change reaches the
    host once it is pushed.
    """
    config = shlex.quote(_setting("STUDIO_HOST_DOCKER_CONFIG"))
    root = shlex.quote(_setting("STUDIO_HOST_ROOT"))
    tag = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    image = f"{REGISTRY_IMAGE}:{tag}"
    _run(["gh", "workflow", "run", WORKFLOW, "-R", REPOSITORY, "-f", f"tag={tag}"])
    _run(["gh", "run", "watch", _build_run(tag), "-R", REPOSITORY, "--exit-status"])
    _run(_ssh(f"DOCKER_CONFIG={config} docker pull {image}"))
    _run(_ssh(f"mkdir -p {root} && {_docker_run(image, ['studio-host', 'install'])}"))
    _run(_ssh(f"docker tag {image} {CURRENT}"))
    listing = shlex.join(["docker", "images", REGISTRY_IMAGE, "--format", "{{.Tag}}"])
    stale = [t for t in _tags(_ssh(listing)) if t != tag]
    if stale:
        removal = ["docker", "image", "rm", *(f"{REGISTRY_IMAGE}:{t}" for t in stale)]
        _run(_ssh(shlex.join(removal)))
    logger.info("Deployed {} on {} as {}", image, _setting("STUDIO_HOST"), CURRENT)


@app.command(name="exec")
def exec_(
    arguments: Annotated[
        list[str],
        Parameter(help="A Studio command, e.g. corpus run routine", allow_leading_hyphen=True),
    ],
    /,
) -> None:
    """Run a Studio command in the deployed image, directly when already inside it."""
    _run(arguments if _in_image() else _ssh(_docker_run(CURRENT, arguments)))


def _full_command(run: tuple[str, ...], resume: bool) -> list[str]:
    corpus, workflow, *_ = run
    if corpus in {"large_inputs", "proteobench_f3", "all"}:
        cores = "1"
    elif (
        workflow.startswith("aggregate")
        or "pmultiqc" in workflow
        or workflow == "proteobench_plasma"
    ):
        cores = "4"
    else:
        cores = STAGE_CORES
    return [
        "corpus",
        "run",
        *run,
        "--cores",
        cores,
        "--strict",
        "--no-force" if resume else "--force",
    ]


def _dataset_results(run: tuple[str, ...]) -> dict[str, object]:
    """Summarize only the final reports published for this run, excluding old attempts."""
    corpus, workflow, *_ = run
    fmt = run[run.index("--format") + 1] if "--format" in run else "hdf5"
    root = CONTAINER_ROOT / "apb_outputs" / "corpus" / corpus / workflow / fmt
    index = json.loads((root / "corpus_index.json").read_text())
    exceptions: list[dict[str, str]] = []
    for link in index["reports"]:
        report = json.loads((root / link["path"]).read_text())
        if report["status"] != "succeeded":
            exceptions.append({
                "dataset": report["dataset"]["dataset"],
                "status": report["status"],
                "path": link["path"],
            })
    return {"succeeded": len(index["reports"]) - len(exceptions), "exceptions": exceptions}


def _full_refresh(resume: bool) -> None:
    """Bound aggregate concurrency by running one combination at a time."""
    required = {tool for run in FULL_RUNS for tool in workflow_tools(run[1])}
    missing = sorted(tool for tool in required if shutil.which(tool) is None)
    if missing:
        raise SystemExit(f"Full refresh needs these tools in the image: {missing}")
    _run(["fixture", "download", "all"])
    fixtures = read_rows(CONTAINER_ROOT / "test_data_download" / DOWNLOADS_NAME)
    unavailable = [row["dataset"] for row in fixtures if row["status"] != DOWNLOADED]
    commands = [_full_command(run, resume) for run in FULL_RUNS]
    runs: list[dict[str, object]] = [{"command": cmd, "status": "pending"} for cmd in commands]
    manifest = CONTAINER_ROOT / "full-refresh.json"

    def publish() -> None:
        temp = manifest.with_suffix(".tmp")
        temp.write_text(
            json.dumps(
                {
                    "unavailable": unavailable,
                    "runs": runs,
                },
                indent=2,
            )
        )
        temp.replace(manifest)

    for i, command in enumerate(commands):
        runs[i]["status"] = "running"
        publish()
        try:
            _run(command)
        except subprocess.CalledProcessError:
            runs[i]["status"] = "failed"
        else:
            runs[i]["datasets"] = _dataset_results(FULL_RUNS[i])
            runs[i]["status"] = "succeeded"
        publish()
    failed = sum(record["status"] == "failed" for record in runs)
    if failed or unavailable:
        raise SystemExit(
            f"{failed} commands failed, {len(unavailable)} fixtures unavailable. See {manifest}"
        )


@app.command
def stage(*, all_workflows: bool = False, resume: bool = False) -> None:
    """Download the site's corpora and start all site runs together in one Studio container.

    The runs are independent, each its own Snakemake process and run folder, so a slow run
    holds up no other. A failed dataset is a report; a failed command fails the stage once
    every run has ended.
    """
    if resume and not all_workflows:
        raise SystemExit("--resume requires --all-workflows")
    if not _in_image():
        exec_([
            "studio-host",
            "stage",
            *(["--all-workflows"] if all_workflows else []),
            *(["--resume"] if resume else []),
        ])
        return
    if all_workflows:
        _full_refresh(resume)
        return

    for corpus in dict.fromkeys(run[0] for run in SITE_RUNS):
        _run(["fixture", "download", corpus])
    with ThreadPoolExecutor(max_workers=len(SITE_RUNS)) as pool:
        futures = {
            pool.submit(_run, ["corpus", "run", *run, "--cores", STAGE_CORES, "--strict"]): run
            for run in SITE_RUNS
        }
    failed = [" ".join(run) for future, run in futures.items() if future.exception()]
    if failed:
        raise SystemExit(f"Site runs failed: {'; '.join(failed)}")


@app.command
def install() -> None:
    """Inside the image: write viewers, corpus files, workflow tables and settings to the host.

    The fixture viewer gets the acquisition TOMLs it links under its own ``config/``; a file
    server adds the store as its ``data/`` and ``corpuses/`` as its ``config/corpuses/``. The
    catalog and rules viewers are published with their bundles into ``catalog/`` and ``rules/``.
    Replaces what an earlier deploy wrote there; runs and fixtures are left alone.
    """
    for name in ("viewer", "fixture_viewer", "corpuses", "workflow_tables", *SITES):
        shutil.rmtree(CONTAINER_ROOT / name, ignore_errors=True)
    shutil.copytree(VIEWER_WEB_ROOT, CONTAINER_ROOT / "viewer")
    shutil.copytree(FIXTURE_VIEWER_WEB_ROOT, CONTAINER_ROOT / "fixture_viewer")
    (CONTAINER_ROOT / "fixture_viewer" / "config").mkdir()
    for path in (PROTEOBENCH_CONFIG, ZENODO_CONFIG):
        shutil.copy2(path, CONTAINER_ROOT / "fixture_viewer" / "config" / path.name)
    shutil.copytree(SOURCE / "corpuses", CONTAINER_ROOT / "corpuses")
    shutil.copytree(SOURCE / "workflow_tables", CONTAINER_ROOT / "workflow_tables")
    for name in ("test_data_download", "apb_outputs"):
        (CONTAINER_ROOT / name).mkdir(exist_ok=True)
    save_settings(
        StudioSettings(
            test_data_root=CONTAINER_ROOT / "test_data_download",
            output_root=CONTAINER_ROOT / "apb_outputs",
        ),
        CONTAINER_ROOT / "config" / "apb-studio" / "settings.json",
    )
    for name, bundle in SITES.items():
        _run([name, "publish", str(CONTAINER_ROOT / name), "--bundle", str(bundle)])
    logger.info(
        "Installed viewers, corpus files, workflow tables and settings in {}", CONTAINER_ROOT
    )


def main() -> None:
    """Run the host command-line application."""
    app()


if __name__ == "__main__":
    main()
