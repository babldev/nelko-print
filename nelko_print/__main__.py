"""Allow running as `python3 -m nelko_print`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
