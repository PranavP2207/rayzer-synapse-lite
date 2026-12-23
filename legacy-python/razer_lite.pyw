"""Windowless Windows launcher for Rayzer Synapse Lite (runs with pythonw.exe)."""

import sys
from razer_lite import main

if __name__ == "__main__":
    args = sys.argv[1:] if len(sys.argv) > 1 else ["daemon"]
    raise SystemExit(main(args))
