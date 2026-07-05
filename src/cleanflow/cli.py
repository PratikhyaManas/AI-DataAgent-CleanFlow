from __future__ import annotations

import argparse

from .config import default_paths
from .pipeline import run_pipeline
from .sample_data import generate_sample_data


def main() -> None:
    parser = argparse.ArgumentParser(description="CleanFlow data cleaning pipeline")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate_cmd = subparsers.add_parser("generate-sample", help="Generate messy sample data")
    generate_cmd.add_argument("--size", type=int, default=500)

    subparsers.add_parser("run", help="Run cleaning pipeline")

    args = parser.parse_args()
    paths = default_paths()

    if args.command == "generate-sample":
        df = generate_sample_data(paths.raw_path, size=args.size)
        print(f"Generated {len(df)} rows at {paths.raw_path}")
        return

    stats = run_pipeline(paths)
    print("Pipeline complete")
    print(stats)


if __name__ == "__main__":
    main()
