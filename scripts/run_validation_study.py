#!/usr/bin/env python3
"""Driver for the full hydro validation study.

By default this script prints the study commands. Pass --execute to run them.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONFIGS = [
    PROJECT_ROOT / "studies" / "params_bondi_64x32.txt",
    PROJECT_ROOT / "studies" / "params_bondi_128x64.txt",
    PROJECT_ROOT / "studies" / "params_bondi_256x128.txt",
    PROJECT_ROOT / "studies" / "params_rotating_lambda_0.txt",
    PROJECT_ROOT / "studies" / "params_rotating_lambda_1.txt",
    PROJECT_ROOT / "studies" / "params_rotating_lambda_2p5.txt",
    PROJECT_ROOT / "studies" / "params_rotating_lambda_4.txt",
    PROJECT_ROOT / "studies" / "params_rotating_lambda_5.txt",
]


def run(cmd: list[str], execute: bool) -> None:
    print(" ".join(cmd))
    if execute:
        subprocess.run(cmd, cwd=PROJECT_ROOT, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execute", action="store_true",
                        help="Actually run the full validation study.")
    args = parser.parse_args()

    original_params = PROJECT_ROOT / "params.txt"
    backup_params = PROJECT_ROOT / "params.txt.study_backup"

    if args.execute:
        shutil.copy2(original_params, backup_params)

    try:
        run(["make", "all"], args.execute)
        for config in CONFIGS:
            if not config.exists():
                raise FileNotFoundError(config)
            print(f"\n# Study case: {config.name}")
            if args.execute:
                shutil.copy2(config, original_params)
            else:
                print(f"cp {config} {original_params}")
            run(["make", "run"], args.execute)
            run(["python3", "scripts/generate_figures.py"], args.execute)
    finally:
        if args.execute and backup_params.exists():
            shutil.move(str(backup_params), str(original_params))

    if not args.execute:
        print("\nDry run only. Re-run with --execute to launch the study.")


if __name__ == "__main__":
    main()
