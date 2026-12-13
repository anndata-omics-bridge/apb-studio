# Run Studio on a Docker host

`studio-host` is Studio's command line for running corpora on a remote Docker host, installed with Studio like `corpus` and `fixture`. It has GitHub Actions build the Docker image, pulls it on the host and runs Studio commands inside it there. Runs are written into one host folder, which a file server can serve where they are written; nothing is copied. `uv run studio-host --help` lists the commands.

The host and folder below are examples; Studio names no host.

## Before you start

- The GitHub CLI `gh`, logged in with the `workflow` scope and allowed to run the apb-studio repository's workflows
- SSH access to the host, with your account in its Docker group
- Python 3 and Docker on the host
- Set the SSH destination, Docker configuration directory and data folder on your workstation. For example, in fish

```fish
set -Ux STUDIO_HOST user@docker-host
set -Ux STUDIO_HOST_DOCKER_CONFIG /srv/docker-login
set -Ux STUDIO_HOST_ROOT /srv/apb-studio
```

`STUDIO_HOST` may also be an alias from your SSH config. Docker on your machine is not needed.

## 1. Deploy the image

Each push to Studio's `main` builds the image on GitHub and publishes it to GHCR under the commit SHA, `main` and `latest`. Once the build finishes, update an existing installation on the Docker host.

```bash
apbdock update
```

The launcher checks the image's Studio revision labels, installs its viewers and configuration, and tags the installed image as `apb-studio:current`. If the image is already current, it skips installation. Updating starts no corpus jobs.

For a first deployment or a change confined to a sibling repository, trigger a fresh build and deployment from the workstation.

```bash
cd apb_studio
uv run studio-host deploy
```

- Runs the apb-studio workflow `image.yml` and waits for it to build the linux/arm64 image from the pushed `main` commits of Studio and its siblings and publish it to `ghcr.io/anndata-omics-bridge/apb-studio`
- Pulls the image on the host
- Writes the corpus viewer, the fixture viewer, corpus files, workflow tables and settings into `STUDIO_HOST_ROOT`
- Tags the new image `apb-studio:current` and removes older Studio images on the host
- The image records the nine source revisions in its labels. The two optional aggregation workflows require a separate [local installation](install.md).

## 2. Install the Python launcher on the Docker host

On the host, install [src/apb_studio/host/apbdock.py](https://github.com/anndata-omics-bridge/apb-studio/blob/main/src/apb_studio/host/apbdock.py) once. Use the same data folder as above and put `~/.local/bin` on your `PATH`.

```bash
mkdir -p ~/.local/bin ~/.config/apb-studio
curl -fsSL https://raw.githubusercontent.com/anndata-omics-bridge/apb-studio/main/src/apb_studio/host/apbdock.py \
  -o ~/.local/bin/apbdock && chmod +x ~/.local/bin/apbdock
printf '%s\n' /srv/apb-studio > ~/.config/apb-studio/host-root
```

`apbdock` passes the command and arguments to `apb-studio:current`, mounts the configured folder at `/data` and runs as your user. Setting `STUDIO_HOST_ROOT` on the host overrides the saved folder.

## 3. Run Studio commands

See [Running Studio](running.md) for the commands to run one workflow or refresh all published runs. Each site run uses `--cores 20 --strict`.

To start an individual command on the host from your workstation, use `studio-host exec`.

```bash
uv run studio-host exec corpus run routine export_qfeatures --cores 8
uv run studio-host exec fixture download routine
uv run studio-host exec corpus configure
```

## 4. Publish the catalog and rules viewers

```bash
uv run studio-host publish
```

- Runs `catalog publish` and `rules publish` here, on the bundles of your workspace: build them first with `make bundle` in apb-catalog and `make rules-bundle` in apb2
- Copies each viewer into `catalog/` and `rules/` of `STUDIO_HOST_ROOT`: the bundle folders (`data/`, the catalog's `results/`) are replaced, the viewer's assets only added to, so a page a browser still holds keeps working
- Makes the files readable for everyone, so a file server running as another user reads them
- Not part of `deploy`: the viewers change with the catalog and the rules, not with the image

## The host folder

`STUDIO_HOST_ROOT` holds everything, in the workspace's layout. To publish, serve its folders with directory listings, in the layout of [Publish viewers and runs](publishing.md):

| Folder | Content | Serve at |
| --- | --- | --- |
| `viewer/` | Corpus viewer | `/` |
| `apb_outputs/corpus/` | Runs and their index | `/data/` |
| `test_data_download/` | Fixture store | `/fixtures/` and `/fixture-viewer/data/` |
| `fixture_viewer/` | Fixture viewer, with `proteobench.toml` and `zenodo.toml` in its `config/` | `/fixture-viewer/` |
| `corpuses/` | Copied from the image at deploy | `/fixture-viewer/config/corpuses/` |
| `workflow_tables/` | Copied from the image at deploy | not served |
| `catalog/` | Catalog viewer and its bundle, from `publish` | its own site, `apb-catalog/` beside `apb-rules/` |
| `rules/` | Rules viewer and its bundle, from `publish` | its own site, `apb-rules/`; reads its version labels from `../apb-catalog/data/` |
| `config/` | Studio settings for the container | not served |

Hide `.snakemake` and `run.lock` under `/data/`; they are scheduler state. The fixture viewer reads the same store as `/fixtures/`, under its own `data/`. It shows the links of an optional `/fixture-viewer/site.json`, `{"links": [{"label": "Corpus viewer", "href": "../"}]}`, which the file server may add to point back into its site.

## Check a run

- Reports: `apb_outputs/corpus/<corpus>/<workflow>/<format>/reports/*.json`; a failed dataset has `"status": "failed"`
- Summary of failures: `oddities.json` in the same run folder
- Running containers: `docker ps --filter ancestor=apb-studio:current`

## Stopping

Stopping `stage` or `exec` on your machine ends the loop, but the container already started on the host keeps running. Stop it there with `docker stop <id>`.
