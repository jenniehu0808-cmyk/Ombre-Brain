"""Shared fixtures: a synthetic Ombre Brain GitHub backup. No real memory data anywhere."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

MANIFEST = "_ombre_backup_manifest.json"


def bucket_text(bucket_id: str, kind: str, body: str, extra: str = "") -> str:
    return (
        f"---\nid: {bucket_id}\nname: 测试桶 {bucket_id}\ntype: {kind}\nimportance: 5\n"
        f"activation_count: 1\nlast_active: '2026-01-01T00:00:00'\ntags:\n- 测试\n{extra}---\n\n{body}\n"
    )


class Backup:
    """A backup tree on disk plus helpers to (re)write its manifest."""

    def __init__(self, root: Path, prefix: str = "ombre") -> None:
        self.root, self.prefix = root, prefix
        self.dir = root / prefix
        self.listed: dict[str, bytes] = {}

    def add(self, rel: str, data: str | bytes, listed: bool = True) -> Path:
        raw = data.encode("utf-8") if isinstance(data, str) else data
        path = self.dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        if listed:
            self.listed[rel] = raw
        return path

    def add_source(self, text: str, listed: bool = True) -> str:
        raw = text.encode("utf-8")
        ref = "src_" + hashlib.sha256(raw).hexdigest()
        self.add(f"_sources/{ref}.source", raw, listed)
        return ref

    def write_manifest(self, **overrides) -> dict:
        files = [
            {"path": rel, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
            for rel, raw in sorted(self.listed.items())
        ]
        manifest = {
            "schema_version": 1, "source": "ombre-brain", "path_prefix": self.prefix,
            "generated_at": "2026-01-02T00:00:00+00:00", "file_count": len(files),
            "total_bytes": sum(f["bytes"] for f in files), "source_refs_complete": True, "files": files,
        }
        manifest.update(overrides)
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        return manifest


@pytest.fixture
def backup(tmp_path: Path) -> Backup:
    """Six current buckets, one source-evidence file, two stale files outside the manifest."""
    b = Backup(tmp_path / "backup-repo")
    ref = b.add_source("这是一段合成的原文证据。\n第二行。\n")
    b.add("permanent/core_aaaaaaaaaaaa.md", bucket_text("aaaaaaaaaaaa", "permanent", "合成的核心准则。", "pinned: true\n"))
    b.add("dynamic/日常/note_bbbbbbbbbbbb.md", bucket_text("bbbbbbbbbbbb", "dynamic", "合成的日常记忆，带 [[双链]]。"))
    b.add("dynamic/日常/evid_cccccccccccc.md", bucket_text("cccccccccccc", "dynamic", "带原文证据的合成记忆。", f"source_refs:\n- id: {ref}\n  ranges:\n  - [1, 2]\n"))
    b.add("archive/old_dddddddddddd.md", bucket_text("dddddddddddd", "archived", "合成的归档记忆。"))
    b.add("feel/feel_eeeeeeeeeeee.md", bucket_text("eeeeeeeeeeee", "feel", "合成的感受。"))
    b.add("letters/letter_ffffffffffff.md", bucket_text("ffffffffffff", "letter", "合成的信。"))
    b.add("plans/plan_gggggggggggg.md", bucket_text("gggggggggggg", "plan", "合成的计划。"))
    # Stale leftovers: an old path of the archived bucket and a renamed letter.
    b.add("dynamic/日常/old_dddddddddddd.md", bucket_text("dddddddddddd", "dynamic", "归档之前的旧版本。"), listed=False)
    b.add("letters/旧标题_ffffffffffff.md", bucket_text("ffffffffffff", "letter", "改名之前的信。"), listed=False)
    b.write_manifest()
    return b
