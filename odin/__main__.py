"""ODIN — module entry point for `python -m odin`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
