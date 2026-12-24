#!/usr/bin/env python3
# ============================================================
# 千江 (qianjiang) — Ombre Brain 备份体检与恢复
#
# "千江有水千江月"：月亮只有一个，倒影多存几条江。
#
# Ombre Brain 自带的 GitHub 同步会把记忆桶（Markdown）和原文证据推到一个
# 私有仓库。这个工具只做两件上游没有替你做的事：
#
#   audit    体检一份备份（仓库的本地克隆）：清单是否自洽、每个文件的
#            大小和 SHA-256 对不对、有没有重复的桶 ID、原文证据引用是否
#            都在、有没有清单之外的"僵尸文件"、备份有多旧。
#   restore  从备份克隆里恢复出一个全新的 vault 目录。只恢复清单里列出的
#            文件，逐个校验哈希，全部通过才落盘（要么全有，要么全无）。
#
# 另有两件升级预演用的小工具：
#
#   fingerprint  给一个 vault 目录拍"指纹"：每个桶的路径、正文哈希、每个
#                元数据字段的哈希。只存哈希，不存正文和字段值。
#   diff         比两份指纹：哪些桶的正文变了、挪了位置、多了少了哪些
#                字段。用来回答"新版本启动之后，动没动我的桶"。
#
# 为什么不能直接 `git clone` 再整个拷回去：
#   GitHub 同步用的是累积式的 Git Tree，桶被改名、归档或删除之后，旧路径
#   上的文件会一直留在仓库里。清单（_ombre_backup_manifest.json）才是
#   "这一刻库里到底有什么"的唯一依据。整个目录拷回去会把已经归档、
#   已经改名、已经删除的旧版本一起复活。
#
# 只用 Python 标准库；有 PyYAML 时会多做几项 frontmatter 检查。
# 不联网，不改备份，不碰线上实例。
# ============================================================

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

try:  # optional: deeper frontmatter checks
    import yaml  # type: ignore
except Exception:  # pragma: no cover - exercised when PyYAML is absent
    yaml = None

MANIFEST_NAME = "_ombre_backup_manifest.json"
BUCKET_DIRS = ("permanent", "dynamic", "archive", "feel", "plans", "letters")
SOURCE_DIR = "_sources"
SOURCE_NAME_RE = re.compile(r"^src_[0-9a-f]{64}\.source$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_PATH_BYTES = 1024
MAX_FILE_BYTES = 64 * 1024 * 1024
FRONTMATTER_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.S)
EXIT_OK, EXIT_PROBLEM, EXIT_USAGE = 0, 1, 2


class BackupError(Exception):
    """The backup cannot be trusted or the request cannot be carried out."""


@dataclass
class Entry:
    path: str  # POSIX path relative to the backup prefix
    size: int
    sha256: str


@dataclass
class Report:
    backup_root: str = ""
    prefix: str = ""
    manifest_generated_at: str = ""
    commit: str = ""
    commit_time: str = ""
    age_hours: float | None = None
    file_count: int = 0
    total_bytes: int = 0
    by_dir: dict[str, int] = field(default_factory=dict)
    by_type: dict[str, int] = field(default_factory=dict)
    bucket_count: int = 0
    source_count: int = 0
    stale_count: int = 0
    stale_by_dir: dict[str, int] = field(default_factory=dict)
    media_referenced: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict[str, Any]:
        data = dict(self.__dict__)
        data["ok"] = self.ok
        return data


# ------------------------------------------------------------
# Manifest loading and validation
# ------------------------------------------------------------
def _safe_relative_path(raw: Any) -> str:
    """Return the path if it is a safe POSIX-relative backup path, else raise."""
    if not isinstance(raw, str) or not raw:
        raise BackupError(f"清单里有非法路径: {raw!r}")
    if len(raw.encode("utf-8")) > MAX_PATH_BYTES:
        raise BackupError(f"清单路径过长: {raw[:80]}…")
    if "\\" in raw or "\x00" in raw or raw.startswith("/"):
        raise BackupError(f"清单路径不安全: {raw[:120]}")
    parts = PurePosixPath(raw).parts
    if not parts or any(p in ("", ".", "..") for p in parts):
        raise BackupError(f"清单路径不安全: {raw[:120]}")
    if "/".join(parts) != raw:
        raise BackupError(f"清单路径不规范: {raw[:120]}")
    top = parts[0]
    if top == SOURCE_DIR:
        if len(parts) != 2 or not SOURCE_NAME_RE.match(parts[1]):
            raise BackupError(f"原文证据路径不合规: {raw[:120]}")
    elif top in BUCKET_DIRS:
        if len(parts) < 2 or not raw.endswith(".md"):
            raise BackupError(f"桶路径不合规: {raw[:120]}")
    else:
        raise BackupError(f"清单里出现了未知的顶层目录: {top}")
    return raw


def load_manifest(prefix_dir: Path) -> tuple[dict[str, Any], list[Entry]]:
    manifest_path = prefix_dir / MANIFEST_NAME
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise BackupError(
            f"找不到备份清单 {manifest_path}。没有清单就无法区分当前文件和僵尸文件，拒绝继续。"
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise BackupError(f"备份清单读不出来: {exc}") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise BackupError("备份清单的 schema_version 不是 1，这个工具不认识这种格式。")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise BackupError("备份清单里没有文件列表。")

    entries: list[Entry] = []
    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise BackupError("备份清单里有格式错误的条目。")
        path = _safe_relative_path(item.get("path"))
        size, digest = item.get("bytes"), item.get("sha256")
        if isinstance(size, bool) or not isinstance(size, int) or not 0 <= size <= MAX_FILE_BYTES:
            raise BackupError(f"清单条目大小非法: {path}")
        if not isinstance(digest, str) or not SHA256_RE.match(digest):
            raise BackupError(f"清单条目哈希非法: {path}")
        if path in seen:
            raise BackupError(f"清单里有重复路径: {path}")
        seen.add(path)
        entries.append(Entry(path, size, digest))

    if manifest.get("file_count") != len(entries):
        raise BackupError(
            f"清单自相矛盾: file_count={manifest.get('file_count')}，实际列了 {len(entries)} 个文件。"
        )
    if manifest.get("total_bytes") != sum(e.size for e in entries):
        raise BackupError("清单自相矛盾: total_bytes 与各文件大小之和不一致。")
    return manifest, entries


# ------------------------------------------------------------
# File verification
# ------------------------------------------------------------
def _read_verified(prefix_dir: Path, entry: Entry) -> bytes:
    """Read one manifest file from the clone, refusing anything that does not match."""
    src = prefix_dir.joinpath(*PurePosixPath(entry.path).parts)
    # Refuse symlinks anywhere on the path below the prefix: a clone is untrusted input.
    probe = prefix_dir
    for part in PurePosixPath(entry.path).parts:
        probe = probe / part
        if probe.is_symlink():
            raise BackupError(f"备份里有符号链接，拒绝读取: {entry.path}")
    if not src.is_file():
        raise BackupError(f"清单里有、仓库里没有: {entry.path}")
    data = src.read_bytes()
    if len(data) != entry.size:
        raise BackupError(f"大小不符: {entry.path}（清单 {entry.size}，实际 {len(data)}）")
    if hashlib.sha256(data).hexdigest() != entry.sha256:
        raise BackupError(f"SHA-256 不符: {entry.path}")
    if entry.path.startswith(SOURCE_DIR + "/"):
        name = PurePosixPath(entry.path).name
        if name != f"src_{entry.sha256}.source":
            raise BackupError(f"原文证据的文件名与内容哈希不符: {entry.path}")
        try:
            data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise BackupError(f"原文证据不是 UTF-8: {entry.path}") from exc
    return data


def _frontmatter(data: bytes, path: str) -> dict[str, Any]:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BackupError(f"桶文件不是 UTF-8: {path}") from exc
    match = FRONTMATTER_RE.match(text)
    if not match:
        raise BackupError(f"桶文件没有 frontmatter: {path}")
    block = match.group(1)
    if yaml is not None:
        try:
            meta = yaml.safe_load(block)
        except Exception as exc:
            raise BackupError(f"桶文件的 frontmatter 解析失败: {path}: {exc}") from exc
        if not isinstance(meta, dict):
            raise BackupError(f"桶文件的 frontmatter 不是键值表: {path}")
        return meta
    # Fallback without PyYAML: top-level scalars only (enough for id/type).
    meta = {}
    for line in block.splitlines():
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_]*):\s*(.*)$", line)
        if m:
            meta[m.group(1)] = m.group(2).strip().strip("'\"")
    return meta


def _source_ids(meta: dict[str, Any]) -> set[str]:
    """Collect src_<sha256> ids referenced by a bucket's source_refs (any nesting)."""
    found: set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, str):
            found.update(re.findall(r"src_[0-9a-f]{64}", node))
        elif isinstance(node, dict):
            for value in node.values():
                walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                walk(value)

    walk(meta.get("source_refs"))
    return found


def _git_info(repo_dir: Path) -> tuple[str, str, float | None]:
    try:
        out = subprocess.run(
            ["git", "-C", str(repo_dir), "log", "-1", "--format=%H %cI"],
            capture_output=True, text=True, timeout=15, check=True,
        ).stdout.strip()
        commit, when = out.split(" ", 1)
        age = (datetime.now(timezone.utc) - datetime.fromisoformat(when)).total_seconds() / 3600
        return commit, when, round(age, 2)
    except Exception:
        return "", "", None


def resolve_revision(repo_dir: Path, commit: str, at: str) -> str:
    """Turn --commit / --at into a full commit id inside the backup clone."""
    def git(*args: str) -> str:
        done = subprocess.run(["git", "-C", str(repo_dir), *args], capture_output=True, text=True, timeout=60)
        if done.returncode != 0:
            raise BackupError(f"git {' '.join(args[:2])} 失败: {done.stderr.strip()[:200]}")
        return done.stdout.strip()

    if commit:
        return git("rev-parse", "--verify", f"{commit}^{{commit}}")
    found = git("rev-list", "-1", f"--before={at}", "HEAD")
    if not found:
        raise BackupError(
            f"在 {at} 之前找不到同步记录。如果这个克隆是浅克隆，先在里面执行 git fetch --unshallow 取回完整历史。"
        )
    return found


def materialize_revision(repo_dir: Path, revision: str, prefix: str, workdir: Path) -> Path:
    """Extract one past state of the backup (a sync commit) into workdir, files only."""
    done = subprocess.run(
        ["git", "-C", str(repo_dir), "archive", "--format=tar", revision, "--", prefix or "."],
        capture_output=True, timeout=300,
    )
    if done.returncode != 0:
        raise BackupError(f"取不出这个时间点的备份: {done.stderr.decode('utf-8', 'replace').strip()[:200]}")
    root = workdir.resolve()
    with tarfile.open(fileobj=io.BytesIO(done.stdout)) as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile():
                raise BackupError(f"备份历史里有不是普通文件的条目，拒绝展开: {member.name[:120]}")
            dest = (root / member.name).resolve()
            if root not in dest.parents:
                raise BackupError(f"备份历史里有越界路径: {member.name[:120]}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            source = archive.extractfile(member)
            with open(dest, "wb") as handle:
                shutil.copyfileobj(source, handle)
    return root


def inspect_backup(backup_root: Path, prefix: str) -> tuple[Report, dict[str, bytes]]:
    """Verify a backup clone. Returns the report and the verified file bodies."""
    report = Report(backup_root=str(backup_root), prefix=prefix)
    prefix_dir = backup_root / prefix if prefix else backup_root
    verified: dict[str, bytes] = {}
    if not prefix_dir.is_dir():
        report.errors.append(f"备份目录不存在: {prefix_dir}")
        return report, verified

    try:
        manifest, entries = load_manifest(prefix_dir)
    except BackupError as exc:
        report.errors.append(str(exc))
        return report, verified

    report.manifest_generated_at = str(manifest.get("generated_at", ""))
    report.file_count = len(entries)
    report.total_bytes = sum(e.size for e in entries)
    report.by_dir = dict(sorted(Counter(e.path.split("/")[0] for e in entries).items()))
    report.commit, report.commit_time, report.age_hours = _git_info(backup_root)
    if report.age_hours is None and report.manifest_generated_at:
        try:
            generated = datetime.fromisoformat(report.manifest_generated_at)
            if generated.tzinfo is None:
                generated = generated.replace(tzinfo=timezone.utc)
            report.age_hours = round(
                (datetime.now(timezone.utc) - generated).total_seconds() / 3600, 2
            )
        except ValueError:
            pass

    ids: Counter[str] = Counter()
    types: Counter[str] = Counter()
    referenced: set[str] = set()
    available = set()
    for entry in entries:
        try:
            data = _read_verified(prefix_dir, entry)
        except BackupError as exc:
            report.errors.append(str(exc))
            continue
        verified[entry.path] = data
        if entry.path.startswith(SOURCE_DIR + "/"):
            report.source_count += 1
            available.add(PurePosixPath(entry.path).name[: -len(".source")])
            continue
        report.bucket_count += 1
        try:
            meta = _frontmatter(data, entry.path)
        except BackupError as exc:
            report.errors.append(str(exc))
            continue
        bucket_id = str(meta.get("id") or "")
        if not bucket_id:
            report.errors.append(f"桶文件没有 id: {entry.path}")
        ids[bucket_id] += 1
        types[str(meta.get("type") or "?")] += 1
        referenced |= _source_ids(meta)
        if meta.get("media"):
            report.media_referenced += 1

    report.by_type = dict(sorted(types.items()))
    for bucket_id, count in ids.items():
        if bucket_id and count > 1:
            report.errors.append(f"桶 ID 重复 {count} 次: {bucket_id}")
    missing_sources = sorted(referenced - available)
    if missing_sources:
        message = f"有 {len(missing_sources)} 个原文证据被桶引用但不在备份里（例: {missing_sources[0][:20]}…）"
        if manifest.get("source_refs_complete") is True:
            report.errors.append(message + "，而清单声称证据完整。")
        else:
            report.warnings.append(message + "。")
    if report.media_referenced:
        report.warnings.append(
            f"有 {report.media_referenced} 个桶带媒体附件。GitHub 同步不包含 _media/，这些附件不在这份备份里。"
        )
    if yaml is None:
        report.warnings.append("没装 PyYAML，原文证据引用和媒体附件这两项检查没有做。")

    # Files that sit in the repository tree but are not part of the current manifest.
    listed = {e.path for e in entries}
    stale: Counter[str] = Counter()
    for dirpath, dirnames, filenames in os.walk(prefix_dir):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        for name in filenames:
            rel = (Path(dirpath) / name).relative_to(prefix_dir).as_posix()
            if rel == MANIFEST_NAME or rel in listed:
                continue
            stale[rel.split("/")[0]] += 1
    report.stale_count = sum(stale.values())
    report.stale_by_dir = dict(sorted(stale.items()))
    return report, verified


# ------------------------------------------------------------
# Restore
# ------------------------------------------------------------
def restore(backup_root: Path, prefix: str, target: Path) -> Report:
    """Materialise a fresh vault from a verified backup. All-or-nothing."""
    report, verified = inspect_backup(backup_root, prefix)
    if not report.ok:
        return report
    target = target.absolute()
    if target.is_symlink():
        report.errors.append(f"目标是符号链接，拒绝写入: {target}")
        return report
    if target.exists() and (not target.is_dir() or any(target.iterdir())):
        report.errors.append(
            f"目标目录已存在且不为空: {target}。恢复只往全新的空目录里写，绝不覆盖现有的库。"
        )
        return report
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=".qianjiang-restore-", dir=parent))
    except OSError as exc:
        report.errors.append(f"无法在 {parent} 创建暂存目录: {exc}")
        return report
    try:
        for rel, data in verified.items():
            dest = staging.joinpath(*PurePosixPath(rel).parts)
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        for name in BUCKET_DIRS:
            (staging / name).mkdir(exist_ok=True)
        # Re-read what was written: the disk copy must match the manifest too.
        for rel, data in verified.items():
            written = staging.joinpath(*PurePosixPath(rel).parts).read_bytes()
            if hashlib.sha256(written).digest() != hashlib.sha256(data).digest():
                raise BackupError(f"落盘后校验失败: {rel}")
        if target.exists():
            target.rmdir()  # only ever an empty directory at this point
        os.replace(staging, target)
    except (OSError, BackupError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        report.errors.append(f"恢复失败，目标目录未被创建: {exc}")
    return report


# ------------------------------------------------------------
# Vault fingerprint / diff (upgrade rehearsal)
# ------------------------------------------------------------
def _digest(value: Any) -> str:
    text = json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def fingerprint(vault: Path) -> dict[str, Any]:
    """Hash-only description of a vault: enough to see what changed, nothing readable."""
    buckets: dict[str, Any] = {}
    unparsed: list[str] = []
    sources: dict[str, str] = {}
    other: dict[str, int] = {}
    for top in sorted(p for p in vault.iterdir()):
        name = top.name
        if top.is_symlink():
            other[name + "@symlink"] = 0
            continue
        if top.is_dir() and name in BUCKET_DIRS:
            for path in sorted(top.rglob("*.md")):
                rel = path.relative_to(vault).as_posix()
                data = path.read_bytes()
                try:
                    meta = _frontmatter(data, rel)
                except BackupError:
                    unparsed.append(rel)
                    continue
                text = data.decode("utf-8")
                body = FRONTMATTER_RE.sub("", text, count=1)
                bucket_id = str(meta.get("id") or rel)
                buckets[bucket_id] = {
                    "path": rel,
                    "dir": name,
                    "file": hashlib.sha256(data).hexdigest()[:16],
                    "body": hashlib.sha256(body.strip().encode("utf-8")).hexdigest()[:16],
                    "meta": {str(k): _digest(v) for k, v in meta.items()},
                }
        elif top.is_dir() and name == SOURCE_DIR:
            for path in sorted(top.glob("*.source")):
                sources[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        elif top.is_dir():
            other[name + "/"] = sum(1 for _ in top.rglob("*") if _.is_file())
        else:
            other[name] = top.stat().st_size
    return {
        "vault": str(vault),
        "taken_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "yaml": yaml is not None,
        "buckets": buckets,
        "sources": sources,
        "unparsed": unparsed,
        "other": other,
    }


# Fields the server is expected to touch simply by running (recall bookkeeping).
VOLATILE_FIELDS = frozenset({"last_active", "activation_count"})


def diff_fingerprints(before: dict[str, Any], after: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Returns (findings, notes). Findings are changes to remembered content or identity."""
    findings: list[str] = []
    notes: list[str] = []
    b, a = before["buckets"], after["buckets"]
    gone, born = sorted(set(b) - set(a)), sorted(set(a) - set(b))
    if gone:
        findings.append(f"消失的桶 {len(gone)} 个: {gone[:8]}")
    if born:
        notes.append(f"新出现的桶 {len(born)} 个: {born[:8]}")
    body_changed, moved = [], Counter()
    added, removed, changed = Counter(), Counter(), Counter()
    for bucket_id in sorted(set(b) & set(a)):
        x, y = b[bucket_id], a[bucket_id]
        if x["body"] != y["body"]:
            body_changed.append(bucket_id)
        if x["path"] != y["path"]:
            moved[f"{x['dir']} → {y['dir']}" if x["dir"] != y["dir"] else f"{x['dir']} 内改名"] += 1
        for key in set(x["meta"]) | set(y["meta"]):
            if key not in x["meta"]:
                added[key] += 1
            elif key not in y["meta"]:
                removed[key] += 1
            elif x["meta"][key] != y["meta"][key]:
                changed[key] += 1
    if body_changed:
        findings.append(f"正文被改动的桶 {len(body_changed)} 个: {body_changed[:8]}")
    for key, count in sorted(removed.items()):
        findings.append(f"字段被删除 [{key}]: {count} 个桶")
    for key, count in sorted(changed.items()):
        target = notes if key in VOLATILE_FIELDS else findings
        target.append(f"字段值变化 [{key}]: {count} 个桶")
    for key, count in sorted(added.items()):
        notes.append(f"新增字段 [{key}]: {count} 个桶")
    for label, count in sorted(moved.items()):
        (findings if "→" in label else notes).append(f"桶文件移动 [{label}]: {count} 个")
    sb, sa = before["sources"], after["sources"]
    if set(sb) - set(sa) or any(sb[k] != sa[k] for k in set(sb) & set(sa)):
        findings.append("原文证据有文件消失或内容变化")
    if after.get("unparsed"):
        findings.append(f"升级后无法解析的桶文件 {len(after['unparsed'])} 个")
    new_other = sorted(set(after["other"]) - set(before["other"]))
    if new_other:
        notes.append("vault 里新出现的文件/目录: " + "  ".join(new_other))
    same_body = len(set(b) & set(a)) - len(body_changed)
    notes.insert(0, f"共同的桶 {len(set(b) & set(a))} 个，其中正文逐字未变 {same_body} 个")
    return findings, notes


# ------------------------------------------------------------
# CLI
# ------------------------------------------------------------
def _print_report(report: Report, *, restored_to: str = "", max_age_hours: float | None = None) -> None:
    out = sys.stdout
    print(f"备份位置      {report.backup_root} （前缀 {report.prefix or '/'}）", file=out)
    if report.commit:
        print(f"备份提交      {report.commit[:12]}  {report.commit_time}", file=out)
    if report.manifest_generated_at:
        print(f"清单生成时间  {report.manifest_generated_at}", file=out)
    if report.age_hours is not None:
        print(f"距今          {report.age_hours:.1f} 小时", file=out)
    print(f"清单文件数    {report.file_count}（桶 {report.bucket_count}，原文证据 {report.source_count}），共 {report.total_bytes} 字节", file=out)
    if report.by_dir:
        print("按目录        " + "  ".join(f"{k}={v}" for k, v in report.by_dir.items()), file=out)
    if report.by_type:
        print("按类型        " + "  ".join(f"{k}={v}" for k, v in report.by_type.items()), file=out)
    if report.stale_count:
        detail = "  ".join(f"{k}={v}" for k, v in report.stale_by_dir.items())
        print(f"僵尸文件      {report.stale_count} 个不在清单里（{detail}）——不会被恢复", file=out)
    else:
        print("僵尸文件      0", file=out)
    for warning in report.warnings:
        print(f"注意          {warning}", file=out)
    for error in report.errors:
        print(f"错误          {error}", file=out)
    if report.ok and max_age_hours is not None and report.age_hours is not None and report.age_hours > max_age_hours:
        print(f"错误          备份已经 {report.age_hours:.1f} 小时没更新，超过了 {max_age_hours:g} 小时的上限。", file=out)
    if restored_to and report.ok:
        print(f"已恢复到      {restored_to}", file=out)
    print("结论          " + ("通过" if report.ok else "未通过"), file=out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="qianjiang",
        description="千江：Ombre Brain GitHub 备份的体检与恢复。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--backup", required=True, help="备份仓库的本地克隆目录")
        p.add_argument("--prefix", default="ombre", help="仓库内的路径前缀（默认 ombre）")
        p.add_argument("--json", dest="json_path", default="", help="把结果另存为 JSON")
        p.add_argument("--commit", default="", help="用备份历史里的某一次同步（提交号），而不是最新的")
        p.add_argument("--at", default="", help="用某个时间点之前最近的一次同步，例如 2026-12-01 或 '2026-12-01 08:00'")

    p_audit = sub.add_parser("audit", help="体检一份备份，不写任何东西")
    common(p_audit)
    p_audit.add_argument("--max-age-hours", type=float, default=None,
                         help="备份超过这么多小时没更新就判为未通过")

    p_restore = sub.add_parser("restore", help="把备份恢复成一个全新的 vault 目录")
    common(p_restore)
    p_restore.add_argument("--target", required=True, help="要创建的 vault 目录（必须不存在或为空）")

    p_fp = sub.add_parser("fingerprint", help="给一个 vault 目录拍指纹（只存哈希）")
    p_fp.add_argument("--vault", required=True)
    p_fp.add_argument("--out", required=True)

    p_diff = sub.add_parser("diff", help="比较两份指纹：升级前后动了什么")
    p_diff.add_argument("before")
    p_diff.add_argument("after")

    args = parser.parse_args(argv)
    if args.command == "fingerprint":
        vault = Path(args.vault).expanduser()
        if not vault.is_dir():
            print(f"vault 目录不存在: {vault}", file=sys.stderr)
            return EXIT_USAGE
        snap = fingerprint(vault)
        Path(args.out).write_text(json.dumps(snap, ensure_ascii=False, indent=1), encoding="utf-8")
        by_dir = Counter(item["dir"] for item in snap["buckets"].values())
        print(f"指纹已写入 {args.out}：桶 {len(snap['buckets'])} 个（"
              + "  ".join(f"{k}={v}" for k, v in sorted(by_dir.items()))
              + f"），原文证据 {len(snap['sources'])} 份，无法解析 {len(snap['unparsed'])} 个")
        return EXIT_OK if not snap["unparsed"] else EXIT_PROBLEM
    if args.command == "diff":
        try:
            before = json.loads(Path(args.before).read_text(encoding="utf-8"))
            after = json.loads(Path(args.after).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"指纹文件读不出来: {exc}", file=sys.stderr)
            return EXIT_USAGE
        findings, notes = diff_fingerprints(before, after)
        for note in notes:
            print("  " + note)
        for finding in findings:
            print("✗ " + finding)
        print("结论 " + ("记忆内容与身份未被改动" if not findings else f"有 {len(findings)} 项需要人看"))
        return EXIT_OK if not findings else EXIT_PROBLEM

    backup_root = Path(args.backup).expanduser()
    if not backup_root.is_dir():
        print(f"备份目录不存在: {backup_root}", file=sys.stderr)
        return EXIT_USAGE

    max_age = None
    restored_to = ""
    history_dir = None
    pinned = ("", "")
    if args.commit and args.at:
        print("--commit 和 --at 只能给一个", file=sys.stderr)
        return EXIT_USAGE
    try:
        if args.commit or args.at:
            revision = resolve_revision(backup_root, args.commit, args.at)
            when = subprocess.run(
                ["git", "-C", str(backup_root), "log", "-1", "--format=%cI", revision],
                capture_output=True, text=True, timeout=15,
            ).stdout.strip()
            history_dir = Path(tempfile.mkdtemp(prefix="qianjiang-history-"))
            backup_root = materialize_revision(backup_root, revision, args.prefix, history_dir)
            pinned = (revision, when)
        if args.command == "audit":
            report, _ = inspect_backup(backup_root, args.prefix)
            max_age = args.max_age_hours
        else:
            target = Path(args.target).expanduser()
            report = restore(backup_root, args.prefix, target)
            restored_to = str(target.absolute())
    except BackupError as exc:
        print(f"错误          {exc}", file=sys.stderr)
        return EXIT_PROBLEM
    finally:
        if history_dir is not None:
            shutil.rmtree(history_dir, ignore_errors=True)
    if pinned[0]:
        report.commit, report.commit_time = pinned
        report.backup_root = f"{args.backup}（历史时间点）"
        try:
            report.age_hours = round(
                (datetime.now(timezone.utc) - datetime.fromisoformat(pinned[1])).total_seconds() / 3600, 2
            )
        except ValueError:
            pass

    stale_age = (
        report.ok and max_age is not None
        and report.age_hours is not None and report.age_hours > max_age
    )
    _print_report(report, restored_to=restored_to, max_age_hours=max_age)
    if args.json_path:
        payload = report.as_dict()
        payload["too_old"] = bool(stale_age)
        Path(args.json_path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return EXIT_OK if report.ok and not stale_age else EXIT_PROBLEM


if __name__ == "__main__":
    sys.exit(main())
