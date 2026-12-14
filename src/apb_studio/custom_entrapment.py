"""Derive a Custom test upload from one downloaded DIA-NN entrapment intermediate."""

import csv
import io

from apb_studio.disk import atomic_write_text
from apb_studio.fixture_store import DOWNLOADED, Store, dataset_key
from apb_studio.table_storage import find_stored_table

SOURCE_REPO = "Results_entrapment_ion_DIA_Astral"
SOURCE_HASH = "036e8040379ed721709580a07f24a6982861f182"
SOURCE = dataset_key(SOURCE_REPO, SOURCE_HASH)
REPO = "derived"
NAME = "custom_entrapment"
DATASET = dataset_key(REPO, NAME)
FOLDER = f"{DATASET}/{SOURCE_HASH}"
COLUMNS = ("Peptide", "Sequence", "Charge", "Q-Value")


def derive(store: Store) -> None:
    """Preserve the server's text, including modifications and q-value precision."""
    folder = store.submission_dir(SOURCE_REPO, SOURCE_HASH)
    source = find_stored_table(folder, "result_performance.csv")
    if source is None:
        raise FileNotFoundError(f"Missing result_performance.csv for {SOURCE}")
    output = io.StringIO()
    writer = csv.writer(output, delimiter="\t", lineterminator="\n")
    writer.writerow(COLUMNS)
    with source.open_text() as stream:
        reader = csv.DictReader(stream)
        if not set(COLUMNS).issubset(reader.fieldnames or ()):
            raise ValueError(f"{source.path} must contain {', '.join(COLUMNS)}")
        count = 0
        for row in reader:
            if not all(row[name] for name in COLUMNS):
                raise ValueError(f"Incomplete precursor at {source.path}:{reader.line_num}")
            writer.writerow(row[name] for name in COLUMNS)
            count += 1
        if not count:
            raise ValueError(f"No precursors in {source.path}")
    atomic_write_text(store.root / FOLDER / "input_file.tsv", output.getvalue())


def download_rows(store: Store) -> list[dict[str, str]]:
    """Keep the derived upload in subsequent manifests, outside the submission catalog."""
    path = store.root / FOLDER / "input_file.tsv"
    if not path.is_file():
        return []
    return [
        {
            "dataset": DATASET,
            "module": "entrapment_dia_astral",
            "repo_name": REPO,
            "intermediate_hash": NAME,
            "software_name": "pb_custom_entrapment",
            "software_version": "",
            "dataset_dir": FOLDER,
            "input_file_path": path.relative_to(store.root).as_posix(),
            "vendor_parameter_file_paths": "",
            "input_file_size_bytes": str(path.stat().st_size),
            "status": DOWNLOADED,
        }
    ]
