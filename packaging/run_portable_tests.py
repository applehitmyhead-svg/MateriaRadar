"""Run the explicitly named portable desktop tests on macOS CI."""

from __future__ import annotations

import subprocess
import sys

from build_support import ROOT

# Keep the Windows-specific legacy workbook path snapshots in the Windows job.
# Each prefix maps to an independently testable desktop subsystem.
PREFIXES = ("test_paths", "test_seed", "test_lock", "test_settings", "test_app", "test_service",
            "test_desktop", "test_scheduler", "test_market", "test_international_sources")


def main() -> int:
    tests = sorted({
        path for prefix in PREFIXES for path in (ROOT / "tests").glob(f"{prefix}*.py")
    })
    if not tests:
        raise RuntimeError("No portable desktop tests found; refusing a silent empty test job")
    return subprocess.run([
        sys.executable, "-m", "pytest", *(str(path.relative_to(ROOT)) for path in tests),
    ], cwd=ROOT).returncode


if __name__ == "__main__":
    raise SystemExit(main())
