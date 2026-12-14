# Run and inspect corpora

A corpus names the datasets to run. A workflow defines the ordered steps for each dataset. For a first conversion, follow [Install and first run](install.md#run-the-routine-corpus). Existing results are available in the [published corpus viewer](https://apps-dev.bfabric.org/proteobridge/apb-studio/).

## Choose inputs and a workflow

Use `uv run fixture download --help` for the available corpora and `uv run corpus workflows` for packaged workflows and their tools. Studio reads named corpora from `corpuses/`. For a run, `all` selects every downloaded dataset. See [Zenodo datasets](datasets.md) for fixture sources outside ProteoBench.

```bash
uv run fixture download routine
uv run corpus run routine convert --no-force
```

`convert` writes all compatible levels. Choose `--format hdf5`, `--format parquet`, or `--format duckdb` for APB storage. Export workflows write their target tool's format. Set `--cores` to limit concurrent dataset jobs. To see the other run flags, use `uv run corpus run --help`. For local paths and defaults, use `uv run corpus configure`.

A known dataset missing from the fixture store gets a `not_downloaded` report. Use `--strict` to make the run stop before scheduling if any selected dataset is missing.

## Low-input quantification

The `proteobench` and `proteobench_f3` inventories include both active HYE designs, `dia_astral_lowinput` and `dia_timstof_lowinput`, and the archived HY design, `dia_singlecell`. Both active designs use twelve runs with a default cutoff of six. Studio checks their SDRF files against the SHA-256 values in the fixture configuration before reuse or replacement.

## Test Custom entrapment

The `custom_entrapment` corpus pairs one DIA-NN submission with a Custom upload derived locally from its server intermediate. The Fixture Manager copies `Peptide`, `Sequence`, `Charge` and `Q-Value` as text to a tab-delimited file under `derived/custom_entrapment/`. The original submission stays intact. The separate `proteobench_entrapment` corpus covers 14 vendor submissions, 11 DIA-NN and three AlphaDIA.

```bash
uv run fixture download custom_entrapment
uv run corpus run custom_entrapment proteobench_entrapment --strict
```

Compare the original's `var.library_q_value` with the derived upload's `layers.q_value` in their score files. The Custom input needs no parameter file. The server CSV rounds q-values, so the reported maximum can differ slightly from the original Parquet value.

## Inspect a run

Start the local viewer with `uv run corpus view` and open `http://127.0.0.1:8766/`. Stop it with `uv run corpus view stop`.

1. In **Runs**, select a corpus, workflow, and format. **Output** shows the observed file extension.
2. In **Run overview**, check **Datasets** for per-dataset status, **Visualizations** for runtime, memory, and file sizes, and **Settings & inputs** for saved configuration. Scoring workflows can also show **Score comparison** against ProteoBench submissions.
3. Open **Show more** on a dataset to inspect its quantification levels and metadata. Use **Inputs & outputs** for individual steps, files, and command logs. **Scheduler log** in **Run overview** covers the full run.

Snakemake can finish successfully while individual datasets report APB failures. Check dataset statuses and open the failed step's logs for the error. See [persisted files](architecture.md#persisted-files) for the reports on disk.

## Rerun or clear results

Runs force a rerun by default and replace the selected corpus/workflow/format's generated results. Use `--no-force` to let Snakemake reuse current results. Preview what would run with `--dry-run`.

```bash
uv run corpus run routine convert --no-force --dry-run
```

A settled run schedules zero jobs. Dry runs preserve existing results. `uv run corpus clean CORPUS WORKFLOW` removes saved results for the pair across formats. Bare `uv run corpus clean` removes every saved run under the configured output root. Both forms preserve fixture inputs.
