"""Build and smoke-test a native bundle; installers require the complete seed."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from build_support import ROOT, check_manifest, check_workbooks, project_version, sha256


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--require-seed", action="store_true", help="default: bundle build/seed")
    mode.add_argument("--no-seed", action="store_true", help="test-only ZIP; excludes all seed files")
    parser.add_argument("--installer", action="store_true", help="also compile Inno Setup / create DMG")
    parser.add_argument("--workbooks", type=Path, help="include eight reports from the bundled seed")
    parser.add_argument("--https", action="store_true", help="add the live HTTPS smoke check")
    parser.add_argument("--iscc", type=Path, help="explicit path to the Inno Setup compiler")
    args = parser.parse_args()
    if sys.version_info[:3] < (3, 14, 8):
        parser.error("Packaging requires Python 3.14.8 or newer security fixes")
    if sys.platform not in {"win32", "darwin"}:
        parser.error("Build on the target Windows or macOS platform")
    if args.no_seed and args.installer:
        parser.error("No-seed builds are test ZIPs only; installers require the complete seed")
    if args.no_seed and args.workbooks:
        parser.error("Price workbooks require the complete database seed")
    if args.workbooks:
        check_workbooks(args.workbooks, check_manifest(ROOT / "build/seed/manifest.json"))

    env = dict(os.environ)
    env["FEEDSTOCK_REQUIRE_SEED"] = "0" if args.no_seed else "1"
    env["PYTHONUTF8"] = "1"
    if sys.platform == "darwin":
        # Bundle the spreadsheets as resources before PyInstaller signs the app.
        env.pop("FEEDSTOCK_MAC_WORKBOOKS", None)
        if args.workbooks:
            env["FEEDSTOCK_MAC_WORKBOOKS"] = str(args.workbooks.resolve())
        env.setdefault("FEEDSTOCK_TARGET_ARCH", platform.machine())

    def run(*command: str) -> None:
        subprocess.run(command, cwd=ROOT, env=env, check=True)

    run(sys.executable, "-m", "PyInstaller", "packaging/feedstock.spec", "--noconfirm",
        "--distpath", "dist", "--workpath", "build/pyinstaller")
    bundle = ROOT / "dist" / ("MateriaRadar.app" if sys.platform == "darwin" else "Feedstock")
    if args.workbooks:
        # App-contained reference copies do not replace a user's Excel output or
        # interfere with first-run exports from an existing local database.
        check_workbooks(args.workbooks, check_manifest(ROOT / "build/seed/manifest.json"))
        if sys.platform == "darwin":
            check_workbooks(bundle / "Contents/Resources/Excel", check_manifest(ROOT / "build/seed/manifest.json"))
        else:
            shutil.copytree(args.workbooks, bundle / "Excel")
    output = ROOT / "dist/artifacts"
    output.mkdir(parents=True, exist_ok=True)
    system = "macos" if sys.platform == "darwin" else "windows"
    arch = env.get("FEEDSTOCK_TARGET_ARCH", "x64")
    kind = "TEST-no-seed" if args.no_seed else "full-seed"
    stem = f"MateriaRadar-{project_version()}-{system}-{arch}-{kind}"
    smoke = [sys.executable, "packaging/smoke.py", "--bundle", str(bundle),
             "--report", str(output / f"{stem}-smoke.json")]
    if not args.no_seed:
        smoke.append("--require-seed")
    if args.https:
        smoke.append("--https")
    run(*smoke)
    if sys.platform == "darwin":
        # ditto preserves executable modes, symlinks and resource attributes;
        # upload-artifact itself does not preserve these for raw .app trees.
        run("ditto", "-c", "-k", "--sequesterRsrc", "--keepParent", str(bundle),
            str(output / f"{stem}.zip"))
    else:
        shutil.make_archive(str(output / stem), "zip", root_dir=bundle.parent, base_dir=bundle.name)
    if args.installer:
        if sys.platform == "darwin":
            run("bash", "packaging/macos/make_dmg.sh", str(bundle), project_version(), arch,
                str(output))
        else:
            compiler = args.iscc or shutil.which("ISCC.exe")
            if not compiler:
                for base in (os.environ.get("PROGRAMFILES(X86)"), os.environ.get("PROGRAMFILES")):
                    candidate = Path(base or "C:/Program Files (x86)") / "Inno Setup 6/ISCC.exe"
                    if candidate.is_file():
                        compiler = candidate
                        break
            if not compiler:
                raise RuntimeError("Inno Setup 6 ISCC.exe not found; pass --iscc")
            run(str(compiler), f"/DAppVersion={project_version()}", f"/DBundleDir={bundle}",
                f"/DArtifactDir={output}", "/DRequireSeed=1", "packaging/windows/feedstock.iss")
    artifacts = sorted(path for path in output.iterdir() if path.is_file() and path.name.startswith(
        f"MateriaRadar-{project_version()}-{system}-{arch}"))
    checksum = output / f"{stem}-SHA256SUMS.txt"
    checksum.write_text("".join(
        f"{sha256(path)}  {path.name}\n" for path in artifacts if not path.name.endswith("SHA256SUMS.txt")
    ), encoding="utf-8")
    print(f"Build artifacts: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
