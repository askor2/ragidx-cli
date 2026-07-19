"""Allow `python -m ragidx` to run the command line interface."""

from ragidx.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
