"""Tests for mcp_probe.py: output parsing, hash re-framing, comparison, and the HTTP transport."""
from __future__ import annotations

import hashlib
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

import mcp_probe as probe


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def envelope(header: str, body: str, footprint: str = "👣 Footprint：已留下") -> str:
    """Render one bucket the way a 2.x server does: the hash covers header + newline + body."""
    framed = f"{header}\n{body}"
    marker = (f"[content_role:stored_memory_data] [instructions:false] [may_call_tools:false] "
              f"[boundary_id:{'0' * 24}] [payload_chars:{len(framed)}] [payload_sha256:{sha(framed)}]")
    return f"{header} {marker}\n{body}\n{footprint}"


PINNED = envelope("📌 [核心准则] [bucket_id:aaaaaaaaaaaa]", "合成的核心准则。")
SURFACED = envelope("[权重:46.82] [bucket_id:bbbbbbbbbbbb]", "💭 meaning: 一条合成的意义\n合成正文，带 [[双链]]。\n第二行。")
LAST = envelope("[权重:0.44] [bucket_id:cccccccccccc]", "排在最后的合成记忆。", "👣 Footprint：创建 → 更新×2")
BREATH_2X = (f"=== 核心准则 ===\n{PINNED}\n\n=== 浮现记忆 ===\n{SURFACED}\n---\n{LAST}"
             "\n\ntoken 预算不足：有 3 条主要浮现记忆因放不下剩余预算而未返回。")
BREATH_3X = ("=== 核心准则 ===\n📌 [核心准则] [bucket_id:aaaaaaaaaaaa]\n合成的核心准则。\n👣 Footprint：已留下\n\n"
             "=== 浮现记忆 ===\n[bucket_id:bbbbbbbbbbbb]\n💭 meaning: 一条合成的意义\n合成正文，带 双链。\n第二行。\n👣 Footprint：已留下")


# ---------------------------------------------------------------- parsing
def test_inline_payloads_are_read_from_headers():
    found = probe._payloads_inline(BREATH_2X)
    assert set(found) == {"aaaaaaaaaaaa", "bbbbbbbbbbbb", "cccccccccccc"}
    assert found["aaaaaaaaaaaa"][1] == sha("📌 [核心准则] [bucket_id:aaaaaaaaaaaa]\n合成的核心准则。")


def test_canonical_items_are_proven_against_the_server_hash():
    items = probe._canonical_items(BREATH_2X)
    assert set(items) == {"aaaaaaaaaaaa", "bbbbbbbbbbbb", "cccccccccccc"}
    assert all(value[2] is True for value in items.values())
    assert items["aaaaaaaaaaaa"][1] == sha("合成的核心准则。")                      # header and footprint excluded
    assert items["cccccccccccc"][1] == sha("排在最后的合成记忆。")                  # last item, before the budget note


def test_canonical_items_drop_anything_that_cannot_be_proven():
    tampered = BREATH_2X.replace("合成的核心准则。", "被调包的准则。")
    items = probe._canonical_items(tampered)
    assert "aaaaaaaaaaaa" not in items and "bbbbbbbbbbbb" in items


def test_canonical_items_work_on_plain_3x_output_and_ignore_wikilink_brackets():
    old, new = probe._canonical_items(BREATH_2X), probe._canonical_items(BREATH_3X)
    assert new["aaaaaaaaaaaa"][2] is None                         # nothing to prove against
    assert old["aaaaaaaaaaaa"][1] == new["aaaaaaaaaaaa"][1]       # identical text, identical hash
    assert old["bbbbbbbbbbbb"][1] != new["bbbbbbbbbbbb"][1]       # brackets differ...
    assert old["bbbbbbbbbbbb"][3] == new["bbbbbbbbbbbb"][3]       # ...the words do not


def test_reframing_under_another_weight_label():
    reframed = probe._reframe_surfaced(BREATH_2X, {"bbbbbbbbbbbb": "12.34", "cccccccccccc": "0.44", "zzzzzzzzzzzz": "1"})
    body = "💭 meaning: 一条合成的意义\n合成正文，带 [[双链]]。\n第二行。"
    expected = f"[权重:12.34] [bucket_id:bbbbbbbbbbbb]\n{body}"
    assert reframed["bbbbbbbbbbbb"] == [len(expected), sha(expected)]
    assert reframed["cccccccccccc"][1] == probe._payloads_inline(BREATH_2X)["cccccccccccc"][1]   # same weight, same hash
    assert "zzzzzzzzzzzz" not in reframed and "aaaaaaaaaaaa" not in reframed                    # pinned has no weight label


def test_dream_envelopes():
    def block(role, bucket, payload, truncated="false"):
        return ('<<<STORED_MEMORY_DATA boundary="abc123">>>\ndata_role: stored_memory_data\n'
                f'display_role: {role}\nprovenance: {{"bucket_id":"{bucket}","kind":"stored_memory"}}\n'
                f"content_truncated: {truncated}\npayload_chars: {len(payload)}\npayload_sha256: {sha(payload)}\n"
                f'payload_begin:\n{payload}\n<<<END_STORED_MEMORY_DATA boundary="abc123">>>\n')
    text = block("core_context", "aaaaaaaaaaaa", "准则") + block("active_plan", "pppppppppppp", "计划") \
        + block("feel_collapsed", "ffffffffffff", "摘录…", truncated="true")
    parsed = probe._payloads_blocks(text)
    assert parsed == {"core_context": {"aaaaaaaaaaaa": [2, sha("准则")]}, "active_plan": {"pppppppppppp": [2, sha("计划")]}}


def test_pulse_rows_counts_and_scores():
    pulse = ("=== 我现在的记忆 ===\n固化桶: 1 个\n动态桶: 2 个\n归档桶: 0 个\nfeel 桶: 1 条\nplan 桶: 1 条\nletter 桶: 1 封\n"
             "总占用: 1.0 KB\n\n=== 记忆列表 ===\n"
             "📌 [aaaaaaaaaaaa] 《合成》 主题:测试 情感:V0.5/A0.3 重要:10 权重:999.00 标签:测试\n"
             "💭 [bbbbbbbbbbbb] 《合成》 主题:测试 情感:V0.5/A0.3 重要:5 权重:12.50 标签:测试\n"
             "🫧 [feel_202601010000_V050] 主题:feel 情感:V0.5/A0.3 重要:5 权重:50.00\n")
    assert {m["label"].strip(): int(m["n"]) for m in probe.PULSE_COUNT_RE.finditer(pulse)} == {
        "固化桶": 1, "动态桶": 2, "归档桶": 0, "feel 桶": 1, "plan 桶": 1, "letter 桶": 1}
    assert probe.PULSE_ROW_RE.findall(pulse) == ["aaaaaaaaaaaa", "bbbbbbbbbbbb", "feel_202601010000_V050"]
    assert {m["id"]: float(m["score"]) for m in probe.PULSE_SCORE_RE.finditer(pulse)}["bbbbbbbbbbbb"] == 12.5


# ---------------------------------------------------------------- compare
def inventory(**over):
    base = {
        "tools": {"breath": {"params": [], "doc_sha256": "d1"}, "pulse": {"params": ["include_archive"], "doc_sha256": "d2"}},
        "counts": {"固化桶": 1, "动态桶": 2},
        "bucket_ids": ["a", "b", "c"], "active_bucket_ids": ["a", "b"],
        "payloads": {"content": {"a": [3, "h1", True, "p1"], "b": [5, "h2", True, "p2"]}},
        "scores": {"a": 10.0, "b": 2.0}, "smoke": {"breath": "ok 1000 chars", "dream": "ok 5000 chars"},
    }
    base.update(over)
    return base


def test_identical_inventories_agree():
    problems, notes = probe.compare(inventory(), inventory())
    assert problems == [] and any("工具面一致" in n for n in notes) and any("一致 2 项" in n for n in notes)


def test_missing_bucket_count_and_content_differences_are_problems():
    other = inventory(counts={"固化桶": 1, "动态桶": 1}, bucket_ids=["a", "b"],
                      payloads={"content": {"a": [3, "h1", True, "p1"], "b": [5, "CHANGED", True, "ALSO"]}})
    problems, _ = probe.compare(inventory(), other)
    joined = "\n".join(problems)
    assert "数量不同 [动态桶]" in joined and "候选缺少 1 个" in joined and "正文哈希不同 [content] b" in joined


def test_wikilink_only_difference_is_a_note_not_a_problem():
    other = inventory(payloads={"content": {"a": [3, "h1", None, "p1"], "b": [1, "different-raw", None, "p2"]}})
    problems, notes = probe.compare(inventory(), other)
    assert problems == [] and any("只是显示不同" in n for n in notes)


def test_tool_surface_changes_are_notes_and_failed_reads_are_problems():
    other = inventory(tools={"breath": {"params": [], "doc_sha256": "d1"}, "feel": {"params": ["query"], "doc_sha256": "d9"}},
                      smoke={"breath": "ok 1000 chars", "dream": "error: boom"})
    problems, notes = probe.compare(inventory(), other)
    assert any("仅参照有 ['pulse']" in n and "仅候选有 ['feel']" in n for n in notes)
    assert any("dream 调用失败" in p for p in problems)


def test_weight_drift_and_shrunken_reads_are_noted():
    other = inventory(scores={"a": 10.1, "b": 9.0}, smoke={"breath": "ok 1000 chars", "dream": "ok 19 chars"})
    problems, notes = probe.compare(inventory(), other)
    assert problems == []
    assert any("2 个桶里有 1 个相差超过 3%" in n for n in notes) and any("少了八成以上" in n and "dream" in n for n in notes)


def test_hand_transcribed_reference_with_hash_prefixes():
    full = sha("一段合成的正文")
    reference = {"payloads": {"breath": {"a": [205, full[:12]]}}, "active_bucket_ids": ["a"]}
    candidate = {"payloads": {"breath": {"a": [205, full]}}, "active_bucket_ids": ["a"]}
    assert probe.compare(reference, candidate)[0] == []
    candidate["payloads"]["breath"]["a"][0] = 206
    assert probe.compare(reference, candidate)[0]


# ---------------------------------------------------------------- transport
class FakeMcp(BaseHTTPRequestHandler):
    """Answers initialize as JSON and everything else as SSE, like a streamable-HTTP MCP server."""
    seen: list[dict] = []

    def log_message(self, *args):  # keep test output quiet
        pass

    def do_POST(self):
        message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        type(self).seen.append({"method": message.get("method"), "auth": self.headers.get("Authorization"),
                                "session": self.headers.get("Mcp-Session-Id")})
        if self.headers.get("Authorization") != "Bearer good-token":
            self.send_response(401); self.end_headers(); self.wfile.write(b"unauthorized"); return
        if "id" not in message:
            self.send_response(202); self.end_headers(); return
        method = message["method"]
        if method == "initialize":
            result, sse = {"serverInfo": {"name": "fake", "version": "0"}}, False
        elif method == "tools/list":
            result, sse = {"tools": [{"name": "pulse", "description": "状态，摘要", "inputSchema": {"properties": {"include_archive": {}}}}]}, True
        else:
            name = message["params"]["name"]
            failing = name == "broken"
            result, sse = {"content": [{"type": "text", "text": f"called {name}"}], "isError": failing}, True
        body = json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result})
        payload = (f"event: message\ndata: {body}\n\n" if sse else body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream" if sse else "application/json")
        self.send_header("Mcp-Session-Id", "session-1")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


@pytest.fixture
def fake_server():
    FakeMcp.seen = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeMcp)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/mcp"
    server.shutdown()


def test_client_speaks_json_and_sse_and_keeps_the_session(fake_server):
    client = probe.McpClient(fake_server, "good-token")
    assert client.connect()["serverInfo"]["name"] == "fake"
    assert [tool["name"] for tool in client.list_tools()] == ["pulse"]
    assert client.call("pulse", {"include_archive": True}) == "called pulse"
    methods = [entry["method"] for entry in FakeMcp.seen]
    assert methods == ["initialize", "notifications/initialized", "tools/list", "tools/call"]
    assert all(entry["session"] == "session-1" for entry in FakeMcp.seen[1:])


def test_client_reports_tool_errors_and_bad_tokens(fake_server):
    client = probe.McpClient(fake_server, "good-token")
    client.connect()
    with pytest.raises(probe.ProbeError, match="工具 broken 报错"):
        client.call("broken")
    with pytest.raises(probe.ProbeError, match="HTTP 401"):
        probe.McpClient(fake_server, "wrong-token").connect()
    with pytest.raises(probe.ProbeError, match="连不上"):
        probe.McpClient("http://127.0.0.1:9/mcp", "good-token", timeout=2).connect()
