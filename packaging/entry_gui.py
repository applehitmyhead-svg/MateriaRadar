"""Windowed entry point; the app handles --smoke and --headless."""

from feedstock.app import main

if __name__ == "__main__":
    raise SystemExit(main())
