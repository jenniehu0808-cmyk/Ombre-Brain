"""Tests for qianjiang.py: audit, restore, fingerprint/diff, point-in-time. Synthetic data only."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import qianjiang as qj
from conftest import MANIFEST, bucket_text

needs_yaml = pytest.mark.skipif(qj.yaml is None, reason="PyYAML not installed")
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


def audit(backup):
    report, verified = qj.inspect_backup(backup.root, backup.prefix)
    return report, verified


# ---------------------------------------------------------------- audit
def test_audit_passes_and_counts(backup):
    report, verified = audit(backup)
    assert report.ok, report.errors
    assert report.file_count == 8 and report.bucket_count == 7 and report.source_count == 1
    assert report.by_dir == {"_sources": 1, "archive": 1, "dynamic": 2, "feel": 1, "letters": 1, "permanent": 1, "plans": 1}
    assert report.stale_count == 2 and report.stale_by_dir == {"dynamic": 1, "letters": 1}
    assert len(verified) == 8


def test_audit_detects_modified_file(backup):
    path = backup.dir / "feel/feel_eeeeeeeeeeee.md"
    path.write_bytes(path.read_bytes().replace("感受".encode(), "篡改".encode()))  # same length, different bytes
    report, _ = audit(backup)
    assert not report.ok and any("SHA-256 不符" in e for e in report.errors)


def test_audit_detects_truncated_and_missing_files(backup):
    (backup.dir / "plans/plan_gggggggggggg.md").write_bytes(b"---\nid: gggggggggggg\n")
    (backup.dir / "archive/old_dddddddddddd.md").unlink()
    report, _ = audit(backup)
    assert any("大小不符" in e for e in report.errors) and any("仓库里没有" in e for e in report.errors)


def test_missing_manifest_is_refused(backup):
    (backup.dir / MANIFEST).unlink()
    report, _ = audit(backup)
    assert not report.ok and "找不到备份清单" in report.errors[0]


@pytest.mark.parametrize("bad_path", [
    "../escape.md", "/etc/passwd.md", "dynamic/../../escape.md", "dynamic\\win.md", "dynamic//double.md",
    "secrets/config.md", "dynamic/not-markdown.txt", "_sources/not-a-hash.source", "permanent", "",
])
def test_unsafe_manifest_paths_are_refused(backup, bad_path):
    manifest = json.loads((backup.dir / MANIFEST).read_text(encoding="utf-8"))
    manifest["files"][0]["path"] = bad_path
    (backup.dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    report, _ = audit(backup)
    assert not report.ok


@pytest.mark.parametrize("override", [
    {"file_count": 99}, {"total_bytes": 1}, {"schema_version": 2}, {"files": []}, {"files": "nope"},
])
def test_inconsistent_manifest_is_refused(backup, override):
    backup.write_manifest(**override)
    report, _ = audit(backup)
    assert not report.ok


def test_duplicate_manifest_path_is_refused(backup):
    manifest = backup.write_manifest()
    manifest["files"].append(dict(manifest["files"][0]))
    manifest["file_count"] += 1
    manifest["total_bytes"] += manifest["files"][0]["bytes"]
    (backup.dir / MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    report, _ = audit(backup)
    assert any("重复路径" in e for e in report.errors)


def test_symlinked_file_is_refused(backup, tmp_path):
    secret = tmp_path / "outside.md"
    secret.write_text("outside the backup", encoding="utf-8")
    victim = backup.dir / "feel/feel_eeeeeeeeeeee.md"
    victim.unlink()
    victim.symlink_to(secret)
    report, _ = audit(backup)
    assert any("符号链接" in e for e in report.errors)


def test_duplicate_bucket_id_is_reported(backup):
    backup.add("dynamic/日常/copy_bbbbbbbbbbbb2.md", bucket_text("bbbbbbbbbbbb", "dynamic", "同一个 ID 的第二个文件。"))
    backup.write_manifest()
    report, _ = audit(backup)
    assert any("桶 ID 重复" in e for e in report.errors)


def test_bucket_without_frontmatter_or_id_is_reported(backup):
    backup.add("dynamic/日常/plain_hhhhhhhhhhhh.md", "没有 frontmatter 的文件\n")
    backup.add("dynamic/日常/noid_iiiiiiiiiiii.md", "---\nname: 没有 id\ntype: dynamic\n---\n\n正文\n")
    backup.write_manifest()
    report, _ = audit(backup)
    assert any("没有 frontmatter" in e for e in report.errors) and any("没有 id" in e for e in report.errors)


def test_source_evidence_must_match_its_name(backup):
    # A listed source whose file name does not equal the hash of its content.
    wrong = "_sources/src_" + "0" * 64 + ".source"
    backup.add(wrong, "内容与文件名里的哈希对不上")
    backup.write_manifest()
    report, _ = audit(backup)
    assert any("文件名与内容哈希不符" in e for e in report.errors)


@needs_yaml
def test_dangling_source_reference(backup):
    for rel in [r for r in backup.listed if r.startswith("_sources/")]:
        del backup.listed[rel]
    backup.write_manifest(source_refs_complete=True)
    report, _ = audit(backup)
    assert any("原文证据被桶引用但不在备份里" in e for e in report.errors)
    backup.write_manifest(source_refs_complete=False)  # older backups: a warning, not a failure
    report, _ = audit(backup)
    assert report.ok and any("原文证据被桶引用但不在备份里" in w for w in report.warnings)


@needs_yaml
def test_media_attachments_are_flagged_as_not_backed_up(backup):
    backup.add("dynamic/日常/media_jjjjjjjjjjjj.md", bucket_text("jjjjjjjjjjjj", "dynamic", "带附件。", "media:\n- path: _media/a.png\n"))
    backup.write_manifest()
    report, _ = audit(backup)
    assert report.ok and report.media_referenced == 1 and any("_media" in w for w in report.warnings)


# ---------------------------------------------------------------- restore
def test_restore_writes_exactly_the_manifest(backup, tmp_path):
    target = tmp_path / "vault"
    report = qj.restore(backup.root, backup.prefix, target)
    assert report.ok, report.errors
    restored = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    assert restored == sorted(backup.listed)                      # nothing stale, nothing missing
    for rel, raw in backup.listed.items():
        assert (target / rel).read_bytes() == raw                # byte-identical
    assert not (target / MANIFEST).exists()
    for name in qj.BUCKET_DIRS:
        assert (target / name).is_dir()


def test_restore_never_resurrects_stale_files(backup, tmp_path):
    target = tmp_path / "vault"
    qj.restore(backup.root, backup.prefix, target)
    assert not (target / "dynamic/日常/old_dddddddddddd.md").exists()
    assert not (target / "letters/旧标题_ffffffffffff.md").exists()
    # A naive copy of the whole tree would have produced both, plus duplicate ids.
    naive = [p for p in (backup.dir).rglob("*dddddddddddd.md")]
    assert len(naive) == 2


def test_restore_refuses_existing_data(backup, tmp_path):
    target = tmp_path / "vault"
    target.mkdir()
    (target / "precious.md").write_text("an existing memory", encoding="utf-8")
    report = qj.restore(backup.root, backup.prefix, target)
    assert not report.ok and "已存在且不为空" in report.errors[0]
    assert sorted(p.name for p in target.iterdir()) == ["precious.md"]   # untouched


def test_restore_into_empty_existing_directory(backup, tmp_path):
    target = tmp_path / "vault"
    target.mkdir()
    assert qj.restore(backup.root, backup.prefix, target).ok
    assert (target / "permanent/core_aaaaaaaaaaaa.md").is_file()


def test_restore_refuses_symlink_target(backup, tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "vault"
    link.symlink_to(real)
    report = qj.restore(backup.root, backup.prefix, link)
    assert not report.ok and "符号链接" in report.errors[0]


def test_failed_verification_creates_nothing(backup, tmp_path):
    (backup.dir / "letters/letter_ffffffffffff.md").write_text("corrupted", encoding="utf-8")
    target = tmp_path / "vault"
    report = qj.restore(backup.root, backup.prefix, target)
    assert not report.ok and not target.exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".qianjiang-restore-")]


def test_restore_is_all_or_nothing_when_the_final_step_fails(backup, tmp_path, monkeypatch):
    def boom(src, dst):
        raise OSError("disk went away")
    monkeypatch.setattr(os, "replace", boom)
    target = tmp_path / "vault"
    report = qj.restore(backup.root, backup.prefix, target)
    assert not report.ok and "未被创建" in report.errors[0]
    assert not target.exists()
    assert not [p for p in tmp_path.iterdir() if p.name.startswith(".qianjiang-restore-")]


# ---------------------------------------------------------------- CLI
def test_cli_exit_codes(backup, tmp_path, capsys):
    assert qj.main(["audit", "--backup", str(backup.root)]) == qj.EXIT_OK
    assert "结论          通过" in capsys.readouterr().out
    assert qj.main(["audit", "--backup", str(tmp_path / "nope")]) == qj.EXIT_USAGE
    out_json = tmp_path / "report.json"
    assert qj.main(["restore", "--backup", str(backup.root), "--target", str(tmp_path / "v"), "--json", str(out_json)]) == qj.EXIT_OK
    assert json.loads(out_json.read_text(encoding="utf-8"))["ok"] is True
    (backup.dir / "feel/feel_eeeeeeeeeeee.md").write_text("x", encoding="utf-8")
    assert qj.main(["audit", "--backup", str(backup.root)]) == qj.EXIT_PROBLEM


def test_cli_flags_a_backup_that_stopped_updating(backup, capsys):
    # Manifest says 2026-01-02; any sane "now" is far past a 13-hour limit.
    assert qj.main(["audit", "--backup", str(backup.root), "--max-age-hours", "13"]) == qj.EXIT_PROBLEM
    assert "没更新" in capsys.readouterr().out
    assert qj.main(["audit", "--backup", str(backup.root), "--max-age-hours", "99999999"]) == qj.EXIT_OK


# ---------------------------------------------------------------- fingerprint / diff
def restored_vault(backup, tmp_path, name="vault") -> Path:
    target = tmp_path / name
    assert qj.restore(backup.root, backup.prefix, target).ok
    return target


def test_fingerprint_of_unchanged_vault_has_no_findings(backup, tmp_path):
    vault = restored_vault(backup, tmp_path)
    before, after = qj.fingerprint(vault), qj.fingerprint(vault)
    findings, notes = qj.diff_fingerprints(before, after)
    assert findings == [] and "正文逐字未变 7 个" in notes[0]


def test_fingerprint_holds_hashes_only(backup, tmp_path):
    snap = json.dumps(qj.fingerprint(restored_vault(backup, tmp_path)), ensure_ascii=False)
    assert "合成的" not in snap and "测试桶" not in snap     # neither bodies nor field values leak


@needs_yaml
def test_diff_separates_content_changes_from_bookkeeping(backup, tmp_path):
    vault = restored_vault(backup, tmp_path)
    before = qj.fingerprint(vault)
    note = vault / "dynamic/日常/note_bbbbbbbbbbbb.md"
    # 1) bookkeeping only: last_active / activation_count
    note.write_text(note.read_text(encoding="utf-8").replace("activation_count: 1", "activation_count: 2").replace("2026-01-01T00:00:00", "2026-02-02T00:00:00"), encoding="utf-8")
    findings, notes = qj.diff_fingerprints(before, qj.fingerprint(vault))
    assert findings == [] and any("last_active" in n for n in notes) and any("activation_count" in n for n in notes)
    # 2) a new field is a note, a removed field / changed value / changed body are findings
    text = note.read_text(encoding="utf-8").replace("importance: 5", "importance: 9").replace("tags:\n- 测试\n", "schema: 3\n")
    note.write_text(text.replace("合成的日常记忆", "被改写的记忆"), encoding="utf-8")
    findings, notes = qj.diff_fingerprints(before, qj.fingerprint(vault))
    joined = "\n".join(findings)
    assert "正文被改动的桶 1 个" in joined and "字段被删除 [tags]" in joined and "字段值变化 [importance]" in joined
    assert any("新增字段 [schema]" in n for n in notes)


def test_diff_reports_moved_missing_and_new_buckets(backup, tmp_path):
    vault = restored_vault(backup, tmp_path)
    before = qj.fingerprint(vault)
    (vault / "archive/日常").mkdir(parents=True)
    (vault / "dynamic/日常/note_bbbbbbbbbbbb.md").rename(vault / "archive/日常/note_bbbbbbbbbbbb.md")   # archived
    (vault / "feel/feel_eeeeeeeeeeee.md").unlink()                                                  # lost
    (vault / "dynamic/日常/new_kkkkkkkkkkkk.md").write_text(bucket_text("kkkkkkkkkkkk", "dynamic", "新桶"), encoding="utf-8")
    (vault / "_sources").joinpath(next(p.name for p in (vault / "_sources").iterdir())).write_text("被改动的证据", encoding="utf-8")
    findings, notes = qj.diff_fingerprints(before, qj.fingerprint(vault))
    joined = "\n".join(findings)
    assert "消失的桶 1 个" in joined and "dynamic → archive" in joined and "原文证据" in joined
    assert any("新出现的桶 1 个" in n for n in notes)


# ---------------------------------------------------------------- point in time
@needs_git
def test_restore_from_an_earlier_sync(backup, tmp_path):
    def git(*args):
        subprocess.run(["git", "-C", str(backup.root), *args], check=True, capture_output=True,
                       env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
                            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"})
    git("init", "-q", "-b", "main")
    git("add", "-A"); git("commit", "-q", "-m", "sync 1")
    first = subprocess.run(["git", "-C", str(backup.root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    # Second sync: one memory rewritten, one new memory.
    backup.add("dynamic/日常/note_bbbbbbbbbbbb.md", bucket_text("bbbbbbbbbbbb", "dynamic", "后来被改写成了别的样子。"))
    backup.add("dynamic/日常/later_llllllllllll.md", bucket_text("llllllllllll", "dynamic", "后来才有的记忆。"))
    backup.write_manifest()
    git("add", "-A"); git("commit", "-q", "-m", "sync 2")

    now, then = tmp_path / "now", tmp_path / "then"
    assert qj.main(["restore", "--backup", str(backup.root), "--target", str(now)]) == qj.EXIT_OK
    assert qj.main(["restore", "--backup", str(backup.root), "--target", str(then), "--commit", first]) == qj.EXIT_OK
    assert (now / "dynamic/日常/later_llllllllllll.md").exists() and not (then / "dynamic/日常/later_llllllllllll.md").exists()
    assert "合成的日常记忆" in (then / "dynamic/日常/note_bbbbbbbbbbbb.md").read_text(encoding="utf-8")
    assert "后来被改写" in (now / "dynamic/日常/note_bbbbbbbbbbbb.md").read_text(encoding="utf-8")
    assert qj.main(["audit", "--backup", str(backup.root), "--commit", "no-such-rev"]) == qj.EXIT_PROBLEM
    assert qj.main(["audit", "--backup", str(backup.root), "--commit", first, "--at", "2026-01-01"]) == qj.EXIT_USAGE
