# Run on 39 with apbdock

Connect from your Mac with `ssh -l "$USER" 39`. **Run everything below on 39.** Already in `/scratch/apb-studio`? [Activate the environment](#activate-the-environment) from there.

## Install apbdock

One-time setup for the site owner. Keep the checkout and its environment separate from the shared data in `/scratch/apb-studio`.

```bash
cd /scratch
mkdir -m 700 apb-studio-cli
git clone --depth 1 \
  https://github.com/anndata-omics-bridge/apb-studio.git apb-studio-cli
cd apb-studio-cli
uv sync --frozen
source .venv/bin/activate
```

## Activate the environment

In each new shell, activate the launcher from the data directory or anywhere else on 39.

```bash
source /scratch/apb-studio-cli/.venv/bin/activate
command -v apbdock
apbdock corpus workflows
```

## First image install

**Skip `init` if you already use the published site on 39.** Its data lives in `/scratch/apb-studio`. You can [update the image](#update-the-image) or [test it](#test-the-installation).

For a fresh installation, choose a new or empty data folder. `init` pulls the latest image from GitHub, installs Studio and remembers the folder.

```bash
apbdock init "/scratch/$USER/apb-studio"
```

## Update the image

After the [GitHub build](https://github.com/anndata-omics-bridge/apb-studio/actions/workflows/image.yml) succeeds, pull the latest image. This keeps downloads and results.

```bash
apbdock update
```

To [update the launcher](docker-host.md#2-install-the-python-launcher-on-the-docker-host) as well, run `git pull --ff-only` and `uv sync --frozen` in `/scratch/apb-studio-cli`.

## Test the installation

Check the configuration and list workflows without downloading inputs or starting jobs.

```bash
apbdock corpus configure
apbdock corpus workflows --names
```

## Download and convert

Choose one path. **Routine** downloads a small selection. **All** downloads every configured ProteoBench and Zenodo dataset. A rerun replaces the selected results.

<div class="apb-flow" markdown="1">
<div class="apb-step" markdown="1">

**List workflows and available corpora**

```bash
apbdock corpus workflows
apbdock fixture download --help
```

</div>
<div class="apb-paths" markdown="1">
<div class="apb-step" markdown="1">

**Routine**

```bash
apbdock fixture download routine
```

<span aria-hidden="true">↓</span>

```bash
apbdock corpus run routine convert
```

</div>
<div class="apb-step" markdown="1">

**All datasets**

```bash
apbdock fixture download all
```

<span aria-hidden="true">↓</span>

```bash
apbdock corpus run all convert
```

</div>
</div>
<div class="apb-step" markdown="1">

**[Open the published site's Corpus viewer](https://apps-dev.bfabric.org/proteobridge/apb-studio/)**

Run overview → Datasets → failed steps

</div>
</div>

To preview pending work without converting files, add `--no-force --dry-run` to the run command.

```bash
apbdock corpus run routine convert --no-force --dry-run
```

## Refresh the published runs

One command downloads missing inputs and reruns the [16 site jobs](workflow-reference.md#selected-combinations), including ProteoBench scoring with pMultiQC. It replaces their previous results.

```bash
apbdock stage
```

## Run ProteoBench alone

```bash
apbdock fixture download proteobench
apbdock corpus run proteobench proteobench_pmultiqc --cores 20 --strict
```

To compare FASTA matches with vendor protein assignments, run both scoring workflows.

```bash
apbdock corpus run proteobench proteobench_run --cores 20 --strict
apbdock corpus run proteobench proteobench_run_vendor --cores 20 --strict
```

## Command reference

Choose individual commands below. `fixture download all` fetches every input. `corpus run all` applies **one** workflow to every downloaded dataset.

??? example "Inspect settings, workflows and options"

    ```bash
    apbdock corpus configure
    ```

    ```bash
    apbdock corpus workflows --names
    ```

    ```bash
    apbdock corpus workflow
    ```

    ```bash
    apbdock fixture --help
    ```

    ```bash
    apbdock fixture download --help
    ```

    ```bash
    apbdock corpus --help
    ```

    ```bash
    apbdock corpus run --help
    ```

    ```bash
    apbdock stage --help
    ```

??? example "Download one corpus or all inputs"

    ```bash
    apbdock fixture download apb_examples
    ```

    ```bash
    apbdock fixture download directlfq
    ```

    ```bash
    apbdock fixture download fragpipe_pride
    ```

    ```bash
    apbdock fixture download fragpipe_tmt
    ```

    ```bash
    apbdock fixture download large_inputs
    ```

    ```bash
    apbdock fixture download msstats_plus
    ```

    ```bash
    apbdock fixture download problems
    ```

    ```bash
    apbdock fixture download prolfquabenchmark
    ```

    ```bash
    apbdock fixture download proteobench
    ```

    ```bash
    apbdock fixture download proteobench_entrapment
    ```

    ```bash
    apbdock fixture download proteobench_f3
    ```

    ```bash
    apbdock fixture download proteobench_plasma
    ```

    ```bash
    apbdock fixture download routine
    ```

    ```bash
    apbdock fixture download routine_pb
    ```

    ```bash
    apbdock fixture download all
    ```

??? example "Convert or export a single site run"

    ```bash
    apbdock corpus run routine convert --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine convert --format duckdb --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine convert --format parquet --cores 20 --strict
    ```

    ```bash
    apbdock corpus run problems convert --cores 20 --strict
    ```

    ```bash
    apbdock corpus run proteobench_f3 convert_peptidoform_ion --cores 20 --strict
    ```

    ```bash
    apbdock corpus run proteobench_f3 convert --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_qfeatures --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_msmu --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_alphapepttools --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_prolfqua --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_proteopy --cores 20 --strict
    ```

    ```bash
    apbdock corpus run routine export_qpx_pmultiqc --cores 20 --strict
    ```

    ```bash
    apbdock corpus run large_inputs convert_no_param --cores 20 --strict
    ```

    ```bash
    apbdock corpus run large_inputs convert_no_param --format duckdb --cores 20 --strict
    ```

    ```bash
    apbdock corpus run large_inputs convert_no_param --format parquet --cores 20 --strict
    ```

    ```bash
    apbdock corpus run proteobench proteobench_pmultiqc --cores 20 --strict
    ```

??? example "Other benchmarks and scoring workflows"

    ```bash
    apbdock corpus run routine_pb proteobench_run --strict
    ```

    ```bash
    apbdock corpus run proteobench proteobench --strict
    ```

    ```bash
    apbdock corpus run proteobench proteobench_run --strict
    ```

    ```bash
    apbdock corpus run proteobench proteobench_run_vendor --strict
    ```

    ```bash
    apbdock corpus run proteobench_plasma proteobench_plasma --strict
    ```

    ```bash
    apbdock corpus run proteobench_plasma proteobench_plasma_run --strict
    ```

    ```bash
    apbdock corpus run proteobench_entrapment proteobench_entrapment --strict
    ```

    ```bash
    apbdock corpus run prolfquabenchmark prolfquabenchmark --format parquet --strict
    ```

    ```bash
    apbdock corpus run directlfq convert_no_param --strict
    ```

??? example "Rebuild FASTA databases"

    ```bash
    apbdock fixture databases
    ```

??? example "View, publish and clean up — help only"

    ```bash
    apbdock corpus view --help
    ```

    ```bash
    apbdock corpus view stop --help
    ```

    ```bash
    apbdock fixture view --help
    ```

    ```bash
    apbdock corpus publish --help
    ```

    ```bash
    apbdock catalog --help
    ```

    ```bash
    apbdock rules --help
    ```

    ```bash
    apbdock fixture clean --help
    ```

    ```bash
    apbdock corpus clean --help
    ```

The workflow list includes two [local aggregation workflows](install.md#optional-workflow-tools). The image on 39 has the tools for the other 17 workflows.

If only a sibling repository changed, [trigger a build from the Mac](docker-host.md#1-deploy-the-image).
