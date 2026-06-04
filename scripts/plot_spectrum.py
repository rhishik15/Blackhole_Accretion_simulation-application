#!/usr/bin/env python3
"""Spectrum plotting is disabled for the hydro-only submission workflow."""


def main() -> None:
    raise SystemExit(
        "Spectrum plots require Monte Carlo radiation output. "
        "The current main program is hydro-only; use scripts/generate_figures.py."
    )


if __name__ == "__main__":
    main()
