from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path
from typing import Any

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - Python < 3.11
    tomllib = None  # type: ignore[assignment]

from .doctor import doctor_checks
from .workflows import GenerateOptions, run_generation_workflow


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code)
    return args.func(args)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hfg")
    subparsers = parser.add_subparsers(dest="command", required=True)

    doctor = subparsers.add_parser("doctor", help="Validate local Higgsfield setup.")
    doctor.set_defaults(func=cmd_doctor)

    generate = subparsers.add_parser("generate", help="Generate every video and actor combination.")
    generate.add_argument("--video-dir", type=Path, required=True)
    generate.add_argument("--actor-dir", type=Path, required=True)
    generate.add_argument("--prompt", required=True)
    generate.add_argument("--variants", type=_positive_int, required=True)
    generate.add_argument("--output-dir", type=Path)
    generate.add_argument("--dry-run", action="store_true")
    generate.set_defaults(func=cmd_generate)

    web = subparsers.add_parser("web", help="Start the local operator web UI.")
    web.add_argument("--host", default="127.0.0.1")
    web.add_argument("--port", type=int, default=8765)
    web_open = web.add_mutually_exclusive_group()
    web_open.add_argument("--open", dest="open_browser", action="store_true", default=True)
    web_open.add_argument("--no-open", dest="open_browser", action="store_false")
    web.set_defaults(func=cmd_web)

    return parser


def cmd_doctor(_args: argparse.Namespace) -> int:
    result = doctor_checks()
    for message in result.messages:
        print(message)
    return 0 if result.ok else 1


def cmd_generate(args: argparse.Namespace) -> int:
    config = load_config()
    output_dir = args.output_dir or Path(config.get("output_dir", "runs"))
    if not args.prompt.strip():
        print("Prompt must not be empty.", file=sys.stderr)
        return 1
    try:
        run_generation_workflow(
            GenerateOptions(
                video_dir=args.video_dir,
                actor_dir=args.actor_dir,
                prompt=args.prompt.strip(),
                variants=args.variants,
                output_dir=output_dir,
                dry_run=args.dry_run,
            ),
            log=print,
        )
        return 0
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1


def cmd_web(args: argparse.Namespace) -> int:
    return run_web_server(host=args.host, port=args.port, open_browser=args.open_browser)


def run_web_server(*, host: str, port: int, open_browser: bool) -> int:
    import uvicorn

    if open_browser:
        webbrowser.open(f"http://{host}:{port}/")
    uvicorn.run("hfg.web.app:create_app", host=host, port=port, factory=True)
    return 0


def load_config(path: Path = Path("hfg.toml")) -> dict[str, Any]:
    if not path.exists() or tomllib is None:
        return {}
    with path.open("rb") as handle:
        parsed = tomllib.load(handle)
    return parsed.get("defaults", parsed)


def _positive_int(value: str) -> int:
    parsed = int(value)
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be >= 1")
    return parsed


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
