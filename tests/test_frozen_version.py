"""Frozen upgrade version identity must ignore stale distribution metadata."""
from __future__ import annotations

import importlib.metadata
import json
import runpy
import sys
from pathlib import Path

import pytest

PACKAGE=Path(__file__).resolve().parents[1]/"src"/"feedstock"/"__init__.py"


def evaluate(monkeypatch, tmp_path, content, *, frozen=True):
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.setattr(importlib.metadata, "version", lambda _name: "0.3.13")
    if content is not None:
        (tmp_path/"build-info.json").write_text(content, encoding="utf-8")
    return runpy.run_path(str(PACKAGE))["__version__"]


def test_overlay_upgrade_uses_the_running_bundle_not_old_metadata(monkeypatch, tmp_path):
    old=tmp_path/"feedstock-0.3.13.dist-info"
    old.mkdir()
    (old/"METADATA").write_text("Metadata-Version: 2.1\nName: feedstock\nVersion: 0.3.13\n")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert importlib.metadata.version("feedstock")=="0.3.13"
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    (tmp_path/"build-info.json").write_text(json.dumps({"product_name":"MateriaRadar","version":"0.3.20"}))
    assert runpy.run_path(str(PACKAGE))["__version__"]=="0.3.20"
    assert (old/"METADATA").is_file()


@pytest.mark.parametrize("content", [
    None, "{bad json", "[]", "null",
    '{"product_name":"Other","version":"0.3.20"}',
    '{"product_name":"MateriaRadar","version":"not a release"}',
    '{"product_name":"MateriaRadar","version":13}',
])
def test_unusable_build_information_falls_back_without_crashing(monkeypatch,tmp_path,content):
    assert evaluate(monkeypatch,tmp_path,content)=="0.3.13"


def test_development_uses_its_environment_version(monkeypatch,tmp_path):
    content=json.dumps({"product_name":"MateriaRadar","version":"0.3.20"})
    assert evaluate(monkeypatch,tmp_path,content,frozen=False)=="0.3.13"
