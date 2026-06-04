#!/usr/bin/env python3
"""Compatibility wrapper for the academic Bondi validation figure."""

import sys

from generate_figures import main


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        sys.argv = [sys.argv[0], "--snapshot", sys.argv[1], *sys.argv[2:]]
    main()
