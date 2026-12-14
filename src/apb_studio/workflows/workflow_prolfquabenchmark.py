"""prolfquabenchmark's inputs: a FASTA-annotated APB2 result and prolfquapp's AnnData per dataset.

apb2 converts every level; apb-fasta checks the peptides against the FASTA files and adds their
protein columns, a result kept in the selected storage format. A protein-only result takes the
protein columns alone. apb-export writes prolfquapp's
AnnData as APB2's Parquet result from the vendor files, as it reads no APB2 result. The workflow
table names, per dataset, the apb-export target, the FASTA files (``;``-separated), the sample
annotation (an SDRF or a prolfquapp CSV) whose columns become the export's factors, and optionally
the abundance the target writes as its X.
"""

from __future__ import annotations

from apb_studio.corpus.models import Artifact, StepSpec
from apb_studio.corpus.parameters import optional_parameter_inputs
from apb_studio.corpus.tables import join_workflow, resolve_file
from apb_studio.corpus.workflow_cli import WorkflowContext, main
from apb_studio.workflows.artifacts import representation, result_path
from apb_studio.workflows.conversion import conversion_step
from apb_studio.workflows.export import TOOL, export_step

TOOLS = ("apb2", "apb-fasta", TOOL)
PARAMETER_INPUTS = optional_parameter_inputs
WORKFLOW_COLUMNS = ("dataset", "target", "fasta", "annotation", "abundance")
REQUIRED_COLUMNS = ("dataset", "target", "fasta", "annotation")


def steps(context: WorkflowContext) -> list[StepSpec]:
    """Convert, FASTA-annotate and export the dataset as its table row names."""
    table = context.workflow_table
    if table is None:
        raise ValueError("workflow_prolfquabenchmark.csv is required")
    row = join_workflow(context.dataset.model_dump(), table, on=("dataset",))
    if tuple(row) != WORKFLOW_COLUMNS or not all(row[column] for column in REQUIRED_COLUMNS):
        raise ValueError(f"{table} must have exactly {WORKFLOW_COLUMNS}, {REQUIRED_COLUMNS} filled")
    fastas = tuple(resolve_file(context.data_root, path) for path in row["fasta"].split(";"))
    converted = result_path(context.output_dir, "converted", context.format)
    annotated = result_path(context.output_dir, "fasta-annotated", context.format)
    return [
        conversion_step(context, result_role="converted"),
        StepSpec(
            name="fasta-annotate",
            command=[
                str(context.tool("apb-fasta")),
                "run",
                str(converted),
                *[str(fasta) for fasta in fastas],
                "--output",
                str(annotated),
            ],
            inputs=[
                Artifact(role="converted", path=converted, format=context.format),
                *[Artifact(role="fasta", path=fasta) for fasta in fastas],
            ],
            outputs=[
                Artifact(role="result", path=annotated, format=context.format),
                representation(annotated),
            ],
        ),
        export_step(
            context,
            row["target"],
            fastas=fastas,
            annotation=resolve_file(context.data_root, row["annotation"]),
            extension=".parquet",
            abundance=row["abundance"] or None,
        ),
    ]


if __name__ == "__main__":
    main("prolfquabenchmark", steps)
