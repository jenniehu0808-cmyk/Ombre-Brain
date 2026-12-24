#!/usr/bin/env python3
# ============================================================
# 千江 · MCP 探针
#
# 连上一个正在运行的 Ombre Brain 实例（演练用的临时实例），像模型那样
# 调它的 MCP 工具，把"它记得什么"整理成一份清点表（inventory）：
#   - 工具面：工具名、参数名、描述的哈希
#   - pulse：各类桶的数量、每个桶的 ID
#   - breath / dream / I / letter_read：服务端自己报的
#     payload_chars 和 payload_sha256（逐桶）
#
# 两份清点表可以互相比对（compare 子命令），用来回答：
#   "从备份里救活的这个实例，和线上那个，是不是同一个脑子。"
#
# 只读取 ID、计数和哈希，不落盘任何记忆正文。
# 只用 Python 标准库，自己实现了最小的 MCP Streamable HTTP 客户端。
# 只应该对演练实例使用：breath_search 这类检索会刷新被命中桶的活跃度。
# ============================================================

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2025-03-26"
INLINE_RE = re.compile(
    r"\[bucket_id:(?P<id>[^\]\s]+)\][^\n]*?\[payload_chars:(?P<chars>\d+)\]\s*\[payload_sha256:(?P<sha>[0-9a-f]{64})\]"
)
BLOCK_RE = re.compile(
    r"<<<STORED_MEMORY_DATA boundary=\"[0-9a-f]+\">>>(?P<head>.*?)payload_begin:", re.S
)
PULSE_ROW_RE = re.compile(r"^\S+\s+\[(?P<id>[A-Za-z0-9_]+)\]", re.M)
PULSE_COUNT_RE = re.compile(r"^(?P<label>[^\n:：=]{1,16})[:：]\s*(?P<n>\d+)\s*(?:个|条|封)", re.M)
SELF_RE = re.compile(
    r"\[payload_chars:(?P<chars>\d+)\]\s*\[payload_sha256:(?P<sha>[0-9a-f]{64})\]\n[^\n]*?\s(?P<id>[A-Za-z0-9_]{6,})\s*\n"
)


class ProbeError(Exception):
    pass


class McpClient:
    """Minimal MCP Streamable HTTP client (JSON-RPC over POST, JSON or SSE replies)."""

    def __init__(self, url: str, token: str = "", timeout: float = 120.0) -> None:
        self.url = url
        self.token = token
        self.timeout = timeout
        self.session_id = ""
        self._next_id = 0
        # Talk to the drill instance directly; never route loopback through a proxy.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _post(self, payload: dict[str, Any]) -> dict[str, Any] | None:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
            headers["MCP-Protocol-Version"] = PROTOCOL_VERSION
        request = urllib.request.Request(
            self.url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                session = response.headers.get("Mcp-Session-Id")
                if session:
                    self.session_id = session
                body = response.read().decode("utf-8", errors="replace")
                content_type = response.headers.get("Content-Type", "")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:200]
            raise ProbeError(f"HTTP {exc.code} from {self.url}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise ProbeError(f"连不上 {self.url}: {exc.reason}") from exc
        if "id" not in payload:
            return None
        if "text/event-stream" in content_type:
            for line in body.splitlines():
                if line.startswith("data:"):
                    try:
                        message = json.loads(line[5:].strip())
                    except json.JSONDecodeError:
                        continue
                    if message.get("id") == payload["id"]:
                        return message
            raise ProbeError("SSE 回复里没有找到对应的 JSON-RPC 响应")
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise ProbeError(f"回复不是 JSON: {body[:200]}") from exc

    def _rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self._next_id += 1
        message = self._post(
            {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params or {}}
        )
        if message is None or "error" in message:
            raise ProbeError(f"{method} 失败: {(message or {}).get('error')}")
        return message.get("result")

    def connect(self) -> dict[str, Any]:
        result = self._rpc(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "qianjiang-probe", "version": "1"},
            },
        )
        self._post({"jsonrpc": "2.0", "method": "notifications/initialized"})
        return result or {}

    def list_tools(self) -> list[dict[str, Any]]:
        return (self._rpc("tools/list") or {}).get("tools", [])

    def call(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        result = self._rpc("tools/call", {"name": name, "arguments": arguments or {}}) or {}
        text = "".join(
            part.get("text", "") for part in result.get("content", []) if part.get("type") == "text"
        )
        if result.get("isError"):
            raise ProbeError(f"工具 {name} 报错: {text[:300]}")
        return text


def _norm_doc(text: str) -> str:
    """Normalise a tool description so that punctuation width and spacing do not matter."""
    table = str.maketrans({"，": ",", "：": ":", "；": ";", "（": "(", "）": ")", "！": "!", "？": "?"})
    return re.sub(r"\s+", "", (text or "").translate(table))


def _payloads_inline(text: str) -> dict[str, list[Any]]:
    return {m["id"]: [int(m["chars"]), m["sha"]] for m in INLINE_RE.finditer(text)}


SURFACED_RE = re.compile(
    r"\[权重:(?P<weight>[0-9.]+)\] \[bucket_id:(?P<id>[^\]\s]+)\][^\n]*?"
    r"\[payload_chars:(?P<chars>\d+)\]\s*\[payload_sha256:(?P<sha>[0-9a-f]{64})\]\n"
)
BODY_END_RE = re.compile(r"\n---\n|\n+=== |\n+token 预算不足")


def _reframe_surfaced(text: str, weights: dict[str, str]) -> dict[str, list[Any]]:
    """Re-hash surfaced buckets under another instance's weight label.

    In default breath() the server hashes "[权重:X] [bucket_id:ID]\n<正文>", so the hash
    moves whenever the displayed weight does. To compare two instances fairly we
    recompute that hash with the weight the *reference* instance displayed. A bucket
    is only re-framed after the formula reproduces this instance's own hash.
    """
    out: dict[str, list[Any]] = {}
    for m in SURFACED_RE.finditer(text):
        bucket_id = m["id"]
        if bucket_id not in weights:
            continue
        rest = text[m.end():]
        end = BODY_END_RE.search(rest)
        body = rest[: end.start()] if end else rest
        lines = body.split("\n")
        # The footprint line is appended after the body and is not part of the hash.
        content = "\n".join(lines[:-1]) if len(lines) > 1 and lines[-1].startswith("👣") else body

        def framed(weight: str) -> str:
            return f"[权重:{weight}] [bucket_id:{bucket_id}]\n{content}"

        if hashlib.sha256(framed(m["weight"]).encode()).hexdigest() != m["sha"]:
            continue  # formula does not hold for this bucket; leave the server's own value
        reference = framed(str(weights[bucket_id]))
        out[bucket_id] = [len(reference), hashlib.sha256(reference.encode()).hexdigest()]
    return out


WIKILINK_RE = re.compile(r"\[\[([^\]\n]+)\]\]")
PULSE_SCORE_RE = re.compile(r"^\S+\s+\[(?P<id>[A-Za-z0-9_]+)\][^\n]*?权重:(?P<score>[0-9.]+)", re.M)
ITEM_HEAD_RE = re.compile(r"^(?P<line>[^\n]*\[bucket_id:(?P<id>[^\]\s]+)\][^\n]*)\n", re.M)
ENVELOPE_RE = re.compile(r"\[payload_chars:(\d+)\]\s*\[payload_sha256:([0-9a-f]{64})\]")


def _canonical_items(text: str) -> dict[str, list[Any]]:
    """Hash each returned bucket's own text (meaning lines + body), without any header.

    The result does not depend on weight labels or on which tool returned the bucket,
    and it can be computed from 2.x output (hash envelope) and 3.x output (plain) alike.
    Where a 2.x envelope is present the extraction is proven against the server's own
    hash; items that fail that proof are dropped rather than reported.
    """
    out: dict[str, list[Any]] = {}
    for m in ITEM_HEAD_RE.finditer(text):
        end = BODY_END_RE.search(text, m.end())
        body = text[m.end(): end.start()] if end else text[m.end():]
        lines = body.split("\n")
        if len(lines) > 1 and lines[-1].startswith("👣"):
            body = "\n".join(lines[:-1])
        line = m["line"]
        envelope = ENVELOPE_RE.search(line)
        proven = None
        if envelope:
            header = line.split(" [content_role:", 1)[0]
            proven = hashlib.sha256(f"{header}\n{body}".encode()).hexdigest() == envelope[2]
            if not proven:
                continue
        plain = WIKILINK_RE.sub(r"\1", body)
        out[m["id"]] = [
            len(body),
            hashlib.sha256(body.encode()).hexdigest(),
            proven,
            hashlib.sha256(plain.encode()).hexdigest(),
        ]
    return out


def _payloads_blocks(text: str) -> dict[str, dict[str, list[Any]]]:
    """Parse dream-style envelopes. Returns {display_role: {bucket_id: [chars, sha]}}."""
    out: dict[str, dict[str, list[Any]]] = {}
    for block in BLOCK_RE.finditer(text):
        head = block["head"]
        prov = re.search(r"^provenance:\s*(\{.*\})\s*$", head, re.M)
        role = re.search(r"^display_role:\s*(\S+)", head, re.M)
        chars = re.search(r"^payload_chars:\s*(\d+)", head, re.M)
        sha = re.search(r"^payload_sha256:\s*([0-9a-f]{64})", head, re.M)
        truncated = re.search(r"^content_truncated:\s*true", head, re.M)
        if not (prov and role and chars and sha) or truncated:
            continue
        try:
            bucket_id = json.loads(prov[1]).get("bucket_id")
        except json.JSONDecodeError:
            continue
        if bucket_id:
            out.setdefault(role[1], {})[bucket_id] = [int(chars[1]), sha[1]]
    return out


def take_inventory(
    client: McpClient,
    deep_queries: list[str],
    weights: dict[str, str] | None = None,
    breath_rounds: int = 12,
) -> dict[str, Any]:
    info = client.connect()
    inventory: dict[str, Any] = {
        "server": info.get("serverInfo", {}),
        "tools": {},
        "counts": {},
        "bucket_ids": [],
        "payloads": {},
    }
    for tool in client.list_tools():
        props = sorted((tool.get("inputSchema") or {}).get("properties", {}).keys())
        inventory["tools"][tool["name"]] = {
            "params": props,
            "doc_sha256": hashlib.sha256(_norm_doc(tool.get("description", "")).encode()).hexdigest(),
        }

    pulse = client.call("pulse", {"include_archive": True})
    inventory["counts"] = {m["label"].strip(): int(m["n"]) for m in PULSE_COUNT_RE.finditer(pulse)}
    inventory["bucket_ids"] = sorted(set(PULSE_ROW_RE.findall(pulse)))
    # The same listing without the archive: what a default pulse() shows.
    inventory["active_bucket_ids"] = sorted(
        set(PULSE_ROW_RE.findall(client.call("pulse", {"include_archive": False})))
    )

    # Default breath() shuffles which buckets surface, so sample it a few times.
    surfaced: dict[str, list[Any]] = {}
    reframed: dict[str, list[Any]] = {}
    for _ in range(max(1, breath_rounds)):
        breath_text = client.call("breath")
        surfaced.update(_payloads_inline(breath_text))
        if weights:
            reframed.update(_reframe_surfaced(breath_text, weights))
    surfaced.update(reframed)
    inventory["payloads"]["breath"] = surfaced
    content: dict[str, list[Any]] = {}
    for _ in range(max(1, breath_rounds)):
        content.update(_canonical_items(client.call("breath")))
    try:
        content.update(_canonical_items(
            client.call("breath_advanced", {"max_results": 50, "max_tokens": 20000})
        ))
    except ProbeError:
        pass
    try:
        self_text = client.call("I", {"read": True, "limit": 100})
        inventory["payloads"]["I"] = {m["id"]: [int(m["chars"]), m["sha"]] for m in SELF_RE.finditer(self_text)}
    except ProbeError as exc:
        inventory["payloads"]["I"] = {"_error": str(exc)}
    try:
        # A one-hour window keeps "recent" buckets out, leaving the stable sections:
        # core principles, active plans and feels. (Recent-memory envelopes embed
        # last_active, so they are never comparable between two instances.)
        dream = _payloads_blocks(client.call("dream", {"window_hours": 1}))
        for role, items in dream.items():
            if role != "recent_memory":
                inventory["payloads"][f"dream:{role}"] = items
    except ProbeError as exc:
        inventory["payloads"]["dream"] = {"_error": str(exc)}

    search: dict[str, list[Any]] = {}
    for query in deep_queries:
        try:
            found = client.call("breath_search", {"query": query, "max_results": 50})
        except ProbeError as exc:
            search[f"_error:{query[:20]}"] = [0, str(exc)]
            continue
        search.update(_payloads_inline(found))
        content.update(_canonical_items(found))
    if search:
        inventory["payloads"]["breath_search"] = search
    inventory["payloads"]["content"] = content

    # Does every read path still answer on this data? (size only, never the text)
    smoke: dict[str, str] = {}
    checks: list[tuple[str, str, dict[str, Any]]] = [
        ("breath", "breath", {}),
        ("breath_search", "breath_search", {"query": "纪念日", "max_results": 5}),
        ("breath_advanced:catalog", "breath_advanced", {"catalog": True, "max_results": 50}),
        ("breath_advanced:importance", "breath_advanced", {"importance_min": 9}),
        ("dream", "dream", {"window_hours": 48}),
        ("pulse", "pulse", {"include_archive": False}),
        ("I:read", "I", {"read": True, "limit": 50}),
        ("letter_read", "letter_read", {"limit": 3}),
    ]
    if "feel" in inventory["tools"]:
        checks.append(("feel", "feel", {"query": "纪念日"}))
    else:
        checks.append(("feel(via breath_advanced)", "breath_advanced", {"domain": "feel"}))
    for label, tool, arguments in checks:
        try:
            smoke[label] = f"ok {len(client.call(tool, arguments))} chars"
        except ProbeError as exc:
            smoke[label] = f"error: {str(exc)[:120]}"
    inventory["smoke"] = smoke
    # Read the weights last: on versions where search refreshes a bucket, the calls
    # above have already done so, and the next inventory will see the same state.
    final_pulse = client.call("pulse", {"include_archive": True})
    inventory["scores"] = {m["id"]: float(m["score"]) for m in PULSE_SCORE_RE.finditer(final_pulse)}
    return inventory


# ------------------------------------------------------------
# Write exercise (drill instances only)
# ------------------------------------------------------------
EXERCISE_MARK = "千江演练"


def exercise(client: McpClient) -> dict[str, Any]:
    """Use an instance the way a real session would, with clearly-marked test content.

    Only for a drill copy. It stores a test memory, a plan, a letter and a
    self-note, runs searches (which refresh the buckets they hit) and edits the test
    memory. The point is to see what a version writes to disk during normal use.
    """
    client.connect()
    listing = lambda: set(PULSE_ROW_RE.findall(client.call("pulse", {"include_archive": True})))  # noqa: E731
    before = listing()
    steps: dict[str, str] = {}

    def attempt(label: str, tool: str, arguments: dict[str, Any]) -> None:
        try:
            client.call(tool, arguments)
            steps[label] = "ok"
        except ProbeError as exc:
            steps[label] = f"failed: {str(exc)[:160]}"

    attempt("hold", "hold", {
        "content": f"{EXERCISE_MARK}：这是一条用来检验写入路径的测试记忆，不是真实发生的事。",
        "title": f"{EXERCISE_MARK}测试桶", "tags": f"{EXERCISE_MARK},测试", "importance": 3, "test_data": True,
    })
    attempt("plan", "plan", {"content": f"{EXERCISE_MARK}：一条测试计划，可以直接放弃。", "weight": 0.1})
    attempt("letter_write", "letter_write", {
        "author": "ai", "title": f"{EXERCISE_MARK}测试信", "content": f"{EXERCISE_MARK}：一封测试信件。",
    })
    attempt("I", "I", {"content": f"{EXERCISE_MARK}：一条测试用的自我认知。", "aspect": "patterns"})
    for index, query in enumerate(("纪念日", "记忆库", EXERCISE_MARK)):
        attempt(f"search-{index}", "breath_search", {"query": query, "max_results": 10})
    created = sorted(listing() - before)
    held = ""
    try:
        found = client.call("breath_search", {"query": f"{EXERCISE_MARK}测试桶 检验写入路径", "max_results": 10})
        for m in ITEM_HEAD_RE.finditer(found):
            if m["id"] in created:
                held = m["id"]
                break
    except ProbeError:
        pass
    if held:
        attempt("trace", "trace", {"bucket_id": held, "tags": f"{EXERCISE_MARK},测试,已修改", "importance": 4})
    else:
        steps["trace"] = "skipped: test memory not found by search"
    return {"steps": steps, "created": created, "held": held}


def compare(reference: dict[str, Any], candidate: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Compare two inventories. Returns (problems, notes)."""
    problems: list[str] = []
    notes: list[str] = []

    ref_tools, cand_tools = reference.get("tools", {}), candidate.get("tools", {})
    if ref_tools and cand_tools:
        if set(ref_tools) != set(cand_tools):
            notes.append(
                f"工具面不同: 仅参照有 {sorted(set(ref_tools) - set(cand_tools))}, 仅候选有 {sorted(set(cand_tools) - set(ref_tools))}"
            )
        changed = [n for n in set(ref_tools) & set(cand_tools) if ref_tools[n] != cand_tools[n]]
        if changed:
            notes.append(f"这些工具的参数或描述有变化: {sorted(changed)}")
        if set(ref_tools) == set(cand_tools) and not changed:
            notes.append(f"工具面一致: {len(ref_tools)} 个工具的名字、参数、描述完全相同")

    ref_counts, cand_counts = reference.get("counts", {}), candidate.get("counts", {})
    for label in sorted(set(ref_counts) & set(cand_counts)):
        if ref_counts[label] != cand_counts[label]:
            problems.append(f"数量不同 [{label}]: 参照 {ref_counts[label]} / 候选 {cand_counts[label]}")
    if ref_counts and cand_counts and not any(p.startswith("数量不同") for p in problems):
        shared = sorted(set(ref_counts) & set(cand_counts))
        notes.append("各类数量一致: " + "  ".join(f"{k}={ref_counts[k]}" for k in shared))

    for key, label in (("bucket_ids", "全部桶（含归档）"), ("active_bucket_ids", "未归档的桶")):
        ref_ids, cand_ids = set(reference.get(key, [])), set(candidate.get(key, []))
        if not (ref_ids and cand_ids):
            continue
        if ref_ids - cand_ids:
            problems.append(f"{label}: 候选缺少 {len(ref_ids - cand_ids)} 个: {sorted(ref_ids - cand_ids)[:8]}")
        if cand_ids - ref_ids:
            problems.append(f"{label}: 候选多出 {len(cand_ids - ref_ids)} 个: {sorted(cand_ids - ref_ids)[:8]}")
        if ref_ids == cand_ids:
            notes.append(f"{label}: ID 集合完全一致，{len(ref_ids)} 个")

    matched = checked = 0
    display_only: list[str] = []
    both_canonical = bool(reference.get("payloads", {}).get("content")) and bool(
        candidate.get("payloads", {}).get("content")
    )
    for mode, ref_items in reference.get("payloads", {}).items():
        if both_canonical and mode in ("breath", "breath_search"):
            continue  # header-framed hashes move with the weight label; use "content" instead
        cand_items = candidate.get("payloads", {}).get(mode, {})
        for bucket_id, ref_value in ref_items.items():
            if bucket_id.startswith("_") or bucket_id not in cand_items:
                continue
            checked += 1
            cand_value = cand_items[bucket_id]
            same_chars = int(ref_value[0]) == int(cand_value[0])
            # A reference may carry a hash prefix (hand-transcribed observations).
            same_sha = str(cand_value[1]).startswith(str(ref_value[1])) or str(ref_value[1]).startswith(str(cand_value[1]))
            if same_chars and same_sha:
                matched += 1
            elif mode == "content" and len(ref_value) > 3 and len(cand_value) > 3 and ref_value[3] == cand_value[3]:
                matched += 1
                display_only.append(bucket_id)
            else:
                problems.append(
                    f"正文哈希不同 [{mode}] {bucket_id}: 参照 {ref_value[0]}字/{str(ref_value[1])[:12]} 候选 {cand_value[0]}字/{str(cand_value[1])[:12]}"
                )
    notes.append(f"逐桶正文对账: 可比对 {checked} 项，一致 {matched} 项")
    if display_only:
        notes.append(
            f"其中 {len(display_only)} 个桶只是显示不同：一边输出时去掉了 [[双链]] 的方括号，文字本身相同"
        )

    ref_scores, cand_scores = reference.get("scores", {}), candidate.get("scores", {})
    shared = [b for b in ref_scores if b in cand_scores]
    if shared:
        def moved(bucket: str) -> bool:
            a, b = ref_scores[bucket], cand_scores[bucket]
            return abs(a - b) > max(0.05, 0.03 * max(abs(a), abs(b)))
        drifted = [b for b in shared if moved(b)]
        notes.append(f"权重对比: {len(shared)} 个桶里有 {len(drifted)} 个相差超过 3%")
        if drifted:
            sample = ", ".join(f"{b} {ref_scores[b]:g}→{cand_scores[b]:g}" for b in drifted[:6])
            notes.append(f"  例: {sample}")

    ref_smoke, cand_smoke = reference.get("smoke", {}), candidate.get("smoke", {})
    for label, outcome in cand_smoke.items():
        if outcome.startswith("error"):
            problems.append(f"候选实例的 {label} 调用失败: {outcome}")
    if cand_smoke and not any(v.startswith("error") for v in cand_smoke.values()):
        notes.append(f"候选实例的 {len(cand_smoke)} 条读取路径全部有应答")
    shrunk = [
        label for label in set(ref_smoke) & set(cand_smoke)
        if ref_smoke[label].startswith("ok") and cand_smoke[label].startswith("ok")
        and int(cand_smoke[label].split()[1]) < 0.2 * int(ref_smoke[label].split()[1])
    ]
    if shrunk:
        notes.append(f"这些读取路径在候选实例上返回的内容少了八成以上（行为变了，值得看一眼）: {sorted(shrunk)}")
    return problems, notes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="mcp_probe", description="千江 · MCP 探针")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inv = sub.add_parser("inventory", help="清点一个演练实例")
    p_inv.add_argument("--url", required=True, help="例如 http://127.0.0.1:18101/mcp")
    p_inv.add_argument("--token-file", default="", help="存放静态 Token 的文件（不要把 Token 写在命令行上）")
    p_inv.add_argument("--out", required=True, help="清点表输出路径（JSON）")
    p_inv.add_argument("--query", action="append", default=[], help="额外用 breath_search 取哈希的查询，可重复")
    p_inv.add_argument("--reference", default="",
                       help="参照清点表；用其中记录的权重标签重算 breath 浮现桶的哈希，消除权重随时间变化造成的假差异")

    p_ex = sub.add_parser("exercise", help="在演练实例上做一轮带标记的测试写入（只用于副本）")
    p_ex.add_argument("--url", required=True)
    p_ex.add_argument("--token-file", default="")
    p_ex.add_argument("--out", required=True)

    p_cmp = sub.add_parser("compare", help="比对两份清点表")
    p_cmp.add_argument("reference")
    p_cmp.add_argument("candidate")

    args = parser.parse_args(argv)
    try:
        if args.command == "inventory":
            token = Path(args.token_file).read_text(encoding="utf-8").strip() if args.token_file else ""
            weights, queries = {}, list(args.query)
            if args.reference:
                reference = json.loads(Path(args.reference).read_text(encoding="utf-8"))
                weights = reference.get("weights", {})
                # Replay the searches the reference was observed with, so the same buckets come back.
                queries += [q for q in reference.get("queries", []) if q not in queries]
            inventory = take_inventory(McpClient(args.url, token), queries, weights)
            Path(args.out).write_text(json.dumps(inventory, ensure_ascii=False, indent=1), encoding="utf-8")
            payload_total = sum(len(v) for v in inventory["payloads"].values())
            print(f"工具 {len(inventory['tools'])} 个；桶 {len(inventory['bucket_ids'])} 个；正文哈希 {payload_total} 项")
            print("数量 " + "  ".join(f"{k}={v}" for k, v in inventory["counts"].items()))
            return 0
        if args.command == "exercise":
            token = Path(args.token_file).read_text(encoding="utf-8").strip() if args.token_file else ""
            result = exercise(McpClient(args.url, token))
            Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            for label, outcome in result["steps"].items():
                print(f"  {label:12s} {outcome}")
            print(f"新建的桶 {len(result['created'])} 个: {result['created']}")
            return 0 if all(v == "ok" for v in result["steps"].values()) else 1
        reference = json.loads(Path(args.reference).read_text(encoding="utf-8"))
        candidate = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
        problems, notes = compare(reference, candidate)
        for note in notes:
            print("  " + note)
        for problem in problems:
            print("✗ " + problem)
        print("结论 " + ("一致" if not problems else f"有 {len(problems)} 处不同"))
        return 0 if not problems else 1
    except ProbeError as exc:
        print(f"探针失败: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
