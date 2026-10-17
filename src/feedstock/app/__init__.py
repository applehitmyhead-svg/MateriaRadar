"""Desktop / scheduler entry point. Importing this module does not import Tk."""

from __future__ import annotations

import contextlib
import os
import sys
import traceback
from datetime import datetime
from pathlib import Path


def _headless(argv: list[str]) -> int:
    import argparse

    from ..cli import main as cli_main
    from ..paths import data_dir
    from ..redaction import RedactingWriter

    # Resolve the CLI's global override before creating logs: a scheduled test/custom
    # installation must not leave even its log file in the default production folder.
    early = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    early.add_argument("--data-dir", type=Path)
    try:
        options, _ = early.parse_known_args(argv)
    except argparse.ArgumentError:
        return 2
    if options.data_dir is not None:
        os.environ["FEEDSTOCK_DATA_DIR"] = str(options.data_dir.expanduser().resolve())
    log_dir = data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    with (log_dir / "headless.log").open("a", encoding="utf-8", buffering=1) as handle:
        writer = RedactingWriter(handle)
        with contextlib.redirect_stdout(writer), contextlib.redirect_stderr(writer):
            return _logged_cli(cli_main, argv, writer)


def _logged_cli(cli_main, argv, writer):
    try:
        print(f"\n[{datetime.now().astimezone().isoformat(timespec='seconds')}] headless {argv!r}")
        try:
            result = cli_main(argv or ["desktop-refresh"])
        except SystemExit as exc:
            result = exc.code if isinstance(exc.code, int) else 0 if exc.code is None else 1
        except Exception:
            traceback.print_exc()
            result = 1
        print(f"[{datetime.now().astimezone().isoformat(timespec='seconds')}] exit {result}")
        return result
    finally:
        writer.finish()


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--headless" in args:
        args.remove("--headless")
        return _headless(args)

    import argparse

    parser = argparse.ArgumentParser(description="原料海巡雷達 / MateriaRadar 市場價格資訊中心")
    parser.add_argument("--smoke", action="store_true", help="開啟並自動關閉介面，不抓取或修改資料")
    parser.add_argument("--smoke-output", type=Path, help="將介面驗收結果寫入指定 JSON")
    options = parser.parse_args(args)
    from .window import run

    report_env = os.environ.get("FEEDSTOCK_SMOKE_REPORT")
    return run(smoke=options.smoke,
               smoke_output=options.smoke_output or (Path(report_env) if report_env else None))
