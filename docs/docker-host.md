# Run Studio on a Docker host

`studio-host` is Studio's command line for running corpora on a remote Docker host, installed with Studio like `corpus` and `fixture`. It has GitHub Actions build the Docker image, pulls it on the host and runs Studio commands inside it there. Runs are written into one host folder, which a file server can serve where they are written; nothing is copied. `uv run studio-host --help` lists the commands.

The host and folder below are examples; Studio names no host.

## Before you start

- The GitHub CLI `gh`, logged in with the `workflow` scope and allowed to run the apb-studio repository's workflows
- SSH access to the host, with your account in its Docker group
- On the host, a Docker login to `ghcr.io` with a classic token holding only `read:packages`, in a folder of its own outside the host folder below:

```bash
mkdir -m 700 /srv/docker-login
DOCKER_CONFIG=/srv/docker-login docker login ghcr.io -u <github user>
```

- The host's SSH destination, that login folder and the host folder in three environment variables, for example in fish:

```fish
set -Ux STUDIO_HOST user@docker-host
set -Ux STUDIO_HOST_DOCKER_CONFIG /srv/docker-login
set -Ux STUDIO_HOST_ROOT /srv/apb-studio
```

`STUDIO_HOST` may also be an alias from your SSH config. Docker on your machine is not needed.

## 1. Deploy, after every pushed change

```bash
cd apb_studio
uv run studio-host deploy
```

- Runs the apb-studio workflow `image.yml` and waits for it: it builds the image for linux/arm64 from the `main` commits of Studio and its siblings and pushes it to the private package `ghcr.io/anndata-omics-bridge/apb-studio`, about 7.5 GB. A change reaches the host only once it is pushed
- Pulls the image on the host
- Writes the corpus viewer, the fixture viewer, corpus files, workflow tables and settings into `STUDIO_HOST_ROOT`
- Tags the new image `apb-studio:current` and removes older Studio images on the host
- The image records the nine source revisions in its labels. The two optional aggregation workflows require a separate [local installation](install.md).

## 2. Run everything the site shows on the Docker host

Start a shell in the deployed image on the host. Use the host folder you configured above.

```bash
docker run --rm --init -it --user "$(id -u):$(id -g)" \
  -v /srv/apb-studio:/data apb-studio:current bash
```

Run the same command inside the image or from your configured workstation.

```bash
uv run studio-host stage
```

Inside the image, Studio downloads missing fixtures and starts all entries in `SITE_RUNS` with `--cores 20 --strict`. Each run replaces its previous results. From a workstation, Studio opens one SSH connection and runs that same command in one container on the host.

## 3. Run one command

Inside the image, use the usual Studio commands. The installed commands also work without `uv run`.

```bash
uv run corpus configure
uv run fixture download routine
uv run corpus run routine export_qfeatures --cores 8
```

From your workstation, use `studio-host exec` to run one command on the host.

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
