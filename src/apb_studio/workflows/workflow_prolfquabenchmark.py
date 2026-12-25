"""prolfquabenchmark's inputs: an annotated, FASTA-annotated APB2 result per dataset.

apb2 converts every level and joins the sample annotation to each level's runs; apb-fasta then
checks the peptides against the FASTA files and adds their protein columns, a result kept in the
selected storage format. A protein-only result takes the protein columns alone. The workflow
table names, per dataset, the FASTA files (``;``-separated) and the sample annotation (an SDRF or
a prolfquapp CSV) whose columns join the result's observations.
"""

from __future__ import annotations

from apb_studio.corpus.models import Artifact, StepSpec
from apb_studio.corpus.parameters import optional_parameter_inputs
from apb_studio.corpus.tables import join_workflow, resolve_file
from apb_studio.corpus.workflow_cli import WorkflowContext, main
from apb_studio.workflows.artifacts import representation, result_path
from apb_studio.workflows.conversion import conversion_step

TOOLS = ("apb2", "apb-fasta")
PARAMETER_INPUTS = optional_parameter_inputs
WORKFLOW_COLUMNS = ("dataset", "fasta", "annotation")


def steps(context: WorkflowContext) -> list[StepSpec]:
    """Convert, annotate and FASTA-annotate the dataset as its table row names."""
    table = context.workflow_table
    if table is None:
        raise ValueError("workflow_prolfquabenchmark.csv is required")
    row = join_workflow(context.dataset.model_dump(), table, on=("dataset",))
    if tuple(row) != WORKFLOW_COLUMNS or not all(row.values()):
        raise ValueError(f"{table} must have exactly {WORKFLOW_COLUMNS}, all filled")
    fastas = tuple(resolve_file(context.data_root, path) for path in row["fasta"].split(";"))
    annotation = resolve_file(context.data_root, row["annotation"])
    converted = result_path(context.output_dir, "converted", context.format)
    annotated = result_path(context.output_dir, "annotated", context.format)
    fasta_annotated = result_path(context.output_dir, "fasta-annotated", context.format)
    return [
        conversion_step(context, result_role="converted"),
        StepSpec(
            name="annotate",
            command=[
                str(context.tool("apb2")),
                "annotate",
                str(converted),
                str(annotation),
                str(annotated),
            ],
            inputs=[
                Artifact(role="converted", path=converted, format=context.format),
                Artifact(role="annotation", path=annotation),
            ],
            outputs=[
                Artifact(role="annotated", path=annotated, format=context.format),
                representation(annotated),
            ],
        ),
        StepSpec(
            name="fasta-annotate",
            command=[
                str(context.tool("apb-fasta")),
                "run",
                str(annotated),
                *[str(fasta) for fasta in fastas],
                "--infer-proteins",
                "--output",
                str(fasta_annotated),
            ],
            inputs=[
                Artifact(role="annotated", path=annotated, format=context.format),
                *[Artifact(role="fasta", path=fasta) for fasta in fastas],
            ],
            outputs=[
                Artifact(role="result", path=fasta_annotated, format=context.format),
                representation(fasta_annotated),
            ],
        ),
    ]


if __name__ == "__main__":
    main("prolfquabenchmark", steps)
