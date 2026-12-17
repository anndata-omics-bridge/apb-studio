# APB Studio with the tools its site runs use, for a linux/arm64 Docker host.
#
# Built by the workflow .github/workflows/image.yml, which `studio-host deploy` runs, with the
# anndata_bridge workspace as context, so the sibling packages Studio and the tools name as path
# sources sit beside it as in the workspace. Dockerfile.dockerignore admits only their packaging
# files and src/, Studio's corpus files and workflow tables, which `studio-host deploy` places in
# the host folder, and the scripts of apb-catalog and apb2 that build the catalog and rules
# viewers' bundles.
FROM ghcr.io/astral-sh/uv:0.12.17-python3.13-trixie-slim

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_CACHE_DIR=/root/.cache/uv \
    UV_PROJECT_ENVIRONMENT=/opt/studio \
    UV_TOOL_DIR=/opt/tools \
    UV_TOOL_BIN_DIR=/opt/tools/bin \
    PATH=/opt/studio/bin:/opt/tools/bin:$PATH

# git: Studio and apb-pmultiqc install pmultiqc from a git commit.
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Workstation file modes vary (some files are owner-only); the host user must read them all.
COPY --chmod=a+rX . /src
WORKDIR /src/apb_studio
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-editable \
    --extra samples
# Each tool in its own environment, as `uv tool install` gives them on a workstation.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv tool install /src/apb-export \
    && uv tool install /src/apb-pmultiqc
# The catalog and rules viewers' bundles, where `make bundle` and `make rules-bundle` write them
# in the workspace; `studio-host install` publishes both into the host folder.
RUN cd /src/apb-catalog && python -m scripts.build_bundle \
    && cd /src/apb2 && python -m scripts.build_rules_bundle

# Runs as the host user; settings and every root live in the mounted host folder.
ENV HOME=/tmp \
    APB_STUDIO_IN_IMAGE=1 \
    VIRTUAL_ENV=/opt/studio \
    UV_CACHE_DIR=/tmp/uv-cache \
    XDG_CONFIG_HOME=/data/config
WORKDIR /data
