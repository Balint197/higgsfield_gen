# hfg

[![Tests](https://github.com/Balint197/higgsfield_gen/actions/workflows/tests.yml/badge.svg)](https://github.com/Balint197/higgsfield_gen/actions/workflows/tests.yml)

An unofficial local CLI and operator dashboard for recreating short reference videos with actor images through Higgsfield. It turns folders of source videos and actor images into explicit, inspectable generation jobs.

This project is not affiliated with or endorsed by Higgsfield.

## How it works

One generation always contains exactly one prompt, one source video, and one actor image. Folders define a batch, not a multi-reference request. The app creates the full Cartesian product:

```text
videos × actor images × variants = generations
```

For example, 10 videos, 3 actor images, and 2 variants produce 60 independent generations. Each Higgsfield command still contains only one `--video` and one `--image`.

Source videos are submitted as-is. They are not trimmed, normalized, probed, or transcoded.

## Requirements

- Python 3.11 or newer
- The `higgsfield` CLI installed, authenticated, and available on `PATH`
- A selected Higgsfield workspace with a compatible video model

[`uv`](https://docs.astral.sh/uv/) is recommended for environment and dependency management, but a standard virtual environment also works.

## Install

Clone the repository, then install its dependencies:

```powershell
git clone https://github.com/Balint197/higgsfield_gen.git
Set-Location higgsfield_gen
uv sync
```

Without `uv`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
```

## Check your setup

```powershell
uv run hfg doctor
```

Doctor checks that the Higgsfield CLI is available, a workspace is selected, and the default video model can be discovered. It selects the workspace automatically only when the account has exactly one available workspace.

## Generate

Preview the complete matrix without submitting jobs:

```powershell
uv run hfg generate `
  --video-dir "C:\media\hooks" `
  --actor-dir "C:\media\actors" `
  --prompt "Recreate this video with the actor in the image." `
  --variants 2 `
  --dry-run
```

A dry run writes `runs/<timestamp>/manifest.jsonl` with every planned command. Remove `--dry-run` to submit the jobs. Use `--output-dir` to store manifests somewhere other than `runs`.

Each manifest row records the source video, actor image, variant, prompt, model, command, status, job ID, result URL, and any provider error. A failed request is recorded without stopping later combinations.

If you installed without `uv`, use `hfg` in place of `uv run hfg`.

## Dashboard

```powershell
uv run hfg web --host 127.0.0.1 --port 8765 --open
```

The dashboard provides the same matrix workflow, discovers compatible Higgsfield video models, estimates total cost, runs work in the background, and lists durable manifests. Use `--no-open` to start it without opening a browser.

The estimate sends no local media paths to Higgsfield. It requests a per-job quote and multiplies it by `videos × actor images × variants`.

## Output and local data

Reference media, generated runs, local configuration, and server logs stay on your machine and are ignored by Git:

- `fixtures/`
- `runs/`
- `hfg.toml`
- `server.*.log`

Media paths are passed to the installed Higgsfield CLI only when a generation is submitted. Review a dry-run manifest before submitting a large batch.

## Configuration

Copy `hfg.toml.example` to `hfg.toml` to change the default output directory:

```toml
[defaults]
output_dir = "runs"
```

Command-line options override this local default.

## Development

Install the development dependencies and run the complete checks:

```powershell
uv sync --extra dev
uv run pytest -q
uv build
```

Tests use temporary files and mocked provider calls. They do not require Higgsfield credentials or local media.

## License

Licensed under the [MIT License](LICENSE).
