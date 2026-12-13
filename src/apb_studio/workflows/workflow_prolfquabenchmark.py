"""prolfquabenchmark's inputs: prolfquapp's AnnData as APB2's Parquet result, one per dataset.

The workflow table names, per dataset, the apb-export target, the FASTA files whose columns
apb-fasta adds (``;``-separated), the sample annotation (an SDRF or a prolfquapp CSV) whose
columns become the factors, and optionally the abundance the target writes as its X.
apb-export converts and exports in one call, from its own environment.
"""

from __future__ import annotations

from apb_studio.corpus.models import StepSpec
from apb_studio.corpus.parameters import optional_parameter_inputs
from apb_studio.corpus.tables import join_workflow, resolve_file
from apb_studio.corpus.workflow_cli import WorkflowContext, main
from apb_studio.workflows.export import TOOL, export_step

TOOLS = (TOOL,)
PARAMETER_INPUTS = optional_parameter_inputs
WORKFLOW_COLUMNS = ("dataset", "target", "fasta", "annotation", "abundance")
REQUIRED_COLUMNS = ("dataset", "target", "fasta", "annotation")


def steps(context: WorkflowContext) -> list[StepSpec]:
    """One export of the dataset with the target, FASTA and annotation its table row names."""
    table = context.workflow_table
    if table is None:
        raise ValueError("workflow_prolfquabenchmark.csv is required")
    row = join_workflow(context.dataset.model_dump(), table, on=("dataset",))
    if tuple(row) != WORKFLOW_COLUMNS or not all(row[column] for column in REQUIRED_COLUMNS):
        raise ValueError(f"{table} must have exactly {WORKFLOW_COLUMNS}, {REQUIRED_COLUMNS} filled")
    return [
        export_step(
            context,
            row["target"],
            fastas=tuple(resolve_file(context.data_root, path) for path in row["fasta"].split(";")),
            annotation=resolve_file(context.data_root, row["annotation"]),
            extension=".parquet",
            abundance=row["abundance"] or None,
        )
    ]


if __name__ == "__main__":
    main("prolfquabenchmark", steps)
