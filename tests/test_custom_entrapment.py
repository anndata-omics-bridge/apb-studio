"""The Custom input is derived locally, separate from the real DIA-NN submission."""

import gzip
from pathlib import Path

import pytest

from apb_studio import custom_entrapment as custom
from apb_studio import proteobench_fixtures as fixtures
from apb_studio.corpus.discovery import workflow_parameter_inputs
from apb_studio.corpus.selection import resolve_corpus
from apb_studio.corpus.tables import load_corpus
from apb_studio.corpus.workflow_cli import WorkflowContext
from apb_studio.fixture_store import Store
from apb_studio.table_storage import PlainTables
from apb_studio.workflows.workflow_proteobench_entrapment import steps

ROOT = Path(__file__).parents[1]
WORKFLOW = "proteobench_entrapment"


def test_pair_acquisition_and_parameter_dependencies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = Store(tmp_path / "test_data_download")
    source = store.submission_dir(custom.SOURCE_REPO, custom.SOURCE_HASH)
    source.mkdir(parents=True)
    (source / "input_file.parquet").touch()
    (source / "param_0.txt").touch()
    (source / "summary.json").write_text("{}")
    intermediate = source / "result_performance.csv.gz"
    content = b"Score,Sequence,Charge,Q-Value,Peptide\n1,M[Oxidation]K,2,2.3700e-8,MK\n"
    intermediate.write_bytes(gzip.compress(content))
    store.catalog_csv.write_text(
        "module,repo_name,intermediate_hash,software_name,software_version\n"
        f"entrapment_dia_astral,{custom.SOURCE_REPO},{custom.SOURCE_HASH},DIA-NN,2.5\n"
    )
    corpus = tmp_path / "corpuses/custom_entrapment.csv"
    corpus.parent.mkdir()
    corpus.write_bytes((ROOT / "corpuses" / corpus.name).read_bytes())
    monkeypatch.setattr(fixtures, "catalog", lambda **_kwargs: None)
    monkeypatch.setattr(fixtures, "resources", lambda **_kwargs: None)
    fixtures.acquire(corpus.stem, PlainTables(), store.root)
    selection = resolve_corpus(load_corpus(corpus), store.downloads_csv)
    assert not selection.not_downloaded
    original, derived = selection.datasets
    assert original.dataset == custom.SOURCE
    assert derived.dataset == custom.DATASET
    assert gzip.decompress(intermediate.read_bytes()) == content
    assert (store.root / derived.input_file).read_text() == (
        "Peptide\tSequence\tCharge\tQ-Value\nMK\tM[Oxidation]K\t2\t2.3700e-8\n"
    )
    assert workflow_parameter_inputs(WORKFLOW, store.root, original) == (source / "param_0.txt",)
    assert workflow_parameter_inputs(WORKFLOW, store.root, derived) == ()
    context = WorkflowContext(
        corpus=corpus,
        data_root=store.root,
        dataset=derived,
        workflow_table=ROOT / "workflow_tables" / f"workflow_{WORKFLOW}.csv",
        output_dir=tmp_path / "out",
        report=tmp_path / "report.json",
        tools={"apb-proteobench": Path("apb-proteobench")},
    )
    (step,) = steps(context)
    assert step.command[step.command.index("--software") + 1] == "pb_custom_entrapment"
    assert "--params" not in step.command
    assert [artifact.role for artifact in step.inputs] == ["vendor_table", "fasta"]
    with pytest.raises(ValueError, match="no vendor parameter file"):
        workflow_parameter_inputs(
            WORKFLOW, store.root, original.model_copy(update={"vendor_parameter_files": ()})
        )
    with pytest.raises(ValueError, match="take no vendor"):
        workflow_parameter_inputs(
            WORKFLOW, store.root, original.model_copy(update={"software_name": "Custom"})
        )


def test_invalid_source_cannot_replace_a_custom_upload(tmp_path: Path) -> None:
    store = Store(tmp_path)
    source = store.submission_dir(custom.SOURCE_REPO, custom.SOURCE_HASH)
    source.mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="result_performance"):
        custom.derive(store)
    assert custom.download_rows(store) == []
    intermediate = source / "result_performance.csv"
    header = "Peptide,Sequence,Charge,Q-Value\n"
    intermediate.write_text(header + "AAK,AAK,2,0\n")
    custom.derive(store)
    for invalid in ("Peptide,Charge\n", header, header + "AAK,AAK,2,\n"):
        intermediate.write_text(invalid)
        with pytest.raises(ValueError):
            custom.derive(store)
    assert (store.root / custom.FOLDER / "input_file.tsv").read_text().endswith("AAK\tAAK\t2\t0\n")
