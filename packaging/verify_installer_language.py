"""CI-only installation checks on disposable Windows runners, never a user's install."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path

from build_support import ROOT, project_version


def main():
    if os.environ.get("GITHUB_ACTIONS") != "true" or os.name != "nt":
        raise RuntimeError("Installer verification requires a disposable Windows Actions runner")
    installer = ROOT / "dist/artifacts" / f"MateriaRadar-{project_version()}-windows-x64-setup.exe"
    reports = []
    with tempfile.TemporaryDirectory(prefix="feedstock-language-") as temp:
        work = Path(temp)
        install = work / "Application"
        env = dict(os.environ, FEEDSTOCK_DATA_DIR=str(work / "User data"))
        env.pop("FEEDSTOCK_LANGUAGE", None)
        env.pop("FEEDSTOCK_SMOKE_REPORT", None)
        for chosen, expected in (("english", "en"), ("chinesetraditional", "zh-TW")):
            subprocess.run([str(installer), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                            "/NOICONS", f"/DIR={install}", f"/LANG={chosen}"], check=True, timeout=180)
            assert (install / "ui-language.txt").read_text(encoding="utf-8-sig").strip() == expected
            report_path = work / f"{expected}.json"
            subprocess.run([str(install / "Feedstock.exe"), "--smoke", "--smoke-output", str(report_path)],
                           check=True, env=env, timeout=60)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            assert report["ok"] and report["language"] == expected
            reports.append({"installer_language": chosen, "application_language": expected,
                            "title": report["title"], "dialogs_checked": report["dialogs_checked"]})
        subprocess.run([str(install / "unins000.exe"), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"],
                       check=True, env=env, timeout=120)
    (ROOT / "dist/artifacts/installer-language-smoke.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
