#!/usr/bin/env python3
# ============================================================
# 千江 · OAuth 延续性测试
#
# 回答一个升级时绕不开的问题：
#   "换了版本之后，已经授权过的连接器还能不能用，要不要重新登录？"
#
# 做法（只对演练实例）：
#   acquire  在旧版本的演练实例上，像一个真实的 MCP 客户端那样走完整个
#            OAuth 流程：动态注册客户端 → PKCE 授权（用演练实例的
#            Dashboard 密码）→ 换取 access/refresh token → 用它连 /mcp。
#   check    换成新版本之后，用同一份凭据再试：旧 access token 还认不认、
#            refresh token 能不能换新、换出来的新 token 能不能连 /mcp。
#
# 凭据只属于那个临时实例，随工作目录一起销毁。只用 Python 标准库。
# 需要在服务所在的机器/容器内对 127.0.0.1 运行（OAuth 回调只接受回环地址）。
# ============================================================

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import secrets
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REDIRECT_URI = "http://127.0.0.1:9/qianjiang-callback"
SCOPE_FALLBACK = "mcp"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:  # noqa: D401
        return None


OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())


def http(method: str, url: str, *, data: bytes | None = None, headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], str]:
    request = urllib.request.Request(url, data=data, headers=headers or {}, method=method)
    try:
        with OPENER.open(request, timeout=30) as response:
            return response.status, dict(response.headers), response.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read().decode("utf-8", "replace")


def post_json(url: str, payload: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    status, _, body = http("POST", url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        return status, json.loads(body)
    except json.JSONDecodeError:
        return status, {"raw": body[:200]}


def post_form(url: str, fields: dict[str, str]) -> tuple[int, dict[str, str], str]:
    return http(
        "POST", url, data=urllib.parse.urlencode(fields).encode(),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )


def mcp_initialize(base: str, access_token: str) -> int:
    """Return the HTTP status of an MCP initialize call made with this bearer token."""
    payload = {
        "jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {},
                   "clientInfo": {"name": "qianjiang-oauth", "version": "1"}},
    }
    status, _, _ = http(
        "POST", base + "/mcp", data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", "Accept": "application/json, text/event-stream",
                 "Authorization": f"Bearer {access_token}"},
    )
    return status


def discover(base: str) -> dict[str, Any]:
    status, _, body = http("GET", base + "/.well-known/oauth-authorization-server")
    if status != 200:
        raise SystemExit(f"这个实例没有开 OAuth（/.well-known 返回 {status}）")
    return json.loads(body)


def acquire(base: str, password: str) -> dict[str, Any]:
    meta = discover(base)
    scope = " ".join(meta.get("scopes_supported") or [SCOPE_FALLBACK])
    resource = base + "/mcp"

    status, client = post_json(meta["registration_endpoint"], {
        "client_name": "qianjiang-drill", "redirect_uris": [REDIRECT_URI],
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
        "token_endpoint_auth_method": "none", "scope": scope,
    })
    if status not in (200, 201) or "client_id" not in client:
        raise SystemExit(f"动态注册失败（{status}）: {client}")

    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(12)
    status, headers, body = post_form(meta["authorization_endpoint"], {
        "password": password, "client_id": client["client_id"], "redirect_uri": REDIRECT_URI,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "resource": resource, "scope": scope, "response_type": "code",
    })
    location = headers.get("Location") or headers.get("location") or ""
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    if status not in (302, 303) or "code" not in query or query.get("state", [""])[0] != state:
        raise SystemExit(f"授权没有签发 code（{status}）: {body[:200]}")

    status, _, body = post_form(meta["token_endpoint"], {
        "grant_type": "authorization_code", "code": query["code"][0], "code_verifier": verifier,
        "client_id": client["client_id"], "redirect_uri": REDIRECT_URI, "resource": resource,
    })
    tokens = json.loads(body) if body.startswith("{") else {}
    if status != 200 or "access_token" not in tokens:
        raise SystemExit(f"换 token 失败（{status}）: {body[:200]}")

    connect = mcp_initialize(base, tokens["access_token"])
    if connect != 200:
        raise SystemExit(f"拿到的 access token 连不上 /mcp（{connect}）")
    return {
        "base": base, "resource": resource, "scope": scope,
        "token_endpoint": meta["token_endpoint"], "client_id": client["client_id"],
        "access_token": tokens["access_token"], "refresh_token": tokens.get("refresh_token", ""),
    }


def check(base: str, state: dict[str, Any]) -> list[tuple[str, bool, str]]:
    results: list[tuple[str, bool, str]] = []
    status = mcp_initialize(base, state["access_token"])
    results.append(("升级前签发的 access token 仍可连接 /mcp", status == 200, f"HTTP {status}"))

    refreshed_ok, detail, new_access = False, "升级前没有拿到 refresh token", ""
    if state.get("refresh_token"):
        status, _, body = post_form(discover(base)["token_endpoint"], {
            "grant_type": "refresh_token", "refresh_token": state["refresh_token"],
            "client_id": state["client_id"], "resource": state["resource"],
        })
        tokens = json.loads(body) if body.startswith("{") else {}
        new_access = tokens.get("access_token", "")
        refreshed_ok = status == 200 and bool(new_access)
        detail = f"HTTP {status}" + ("" if refreshed_ok else f" {tokens.get('error', '')}")
    results.append(("升级前的 refresh token 能换出新 token", refreshed_ok, detail))

    if new_access:
        status = mcp_initialize(base, new_access)
        results.append(("换出的新 token 可连接 /mcp", status == 200, f"HTTP {status}"))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="oauth_carryover", description="千江 · OAuth 延续性测试（仅演练实例）")
    sub = parser.add_subparsers(dest="command", required=True)
    p_acq = sub.add_parser("acquire", help="在旧版本演练实例上完成一次 OAuth 授权")
    p_acq.add_argument("--base", default="http://127.0.0.1:8000")
    p_acq.add_argument("--password-file", required=True)
    p_acq.add_argument("--out", required=True)
    p_chk = sub.add_parser("check", help="在新版本演练实例上验证旧凭据")
    p_chk.add_argument("--base", default="http://127.0.0.1:8000")
    p_chk.add_argument("--state", required=True)
    args = parser.parse_args(argv)

    if args.command == "acquire":
        password = Path(args.password_file).read_text(encoding="utf-8").strip()
        state = acquire(args.base.rstrip("/"), password)
        Path(args.out).write_text(json.dumps(state), encoding="utf-8")
        print("旧版本上已完成 OAuth 授权：注册客户端、PKCE 授权、换取 token、连接 /mcp 全部成功")
        return 0
    state = json.loads(Path(args.state).read_text(encoding="utf-8"))
    results = check(args.base.rstrip("/"), state)
    for label, ok, detail in results:
        print(f"  {'✓' if ok else '✗'} {label}（{detail}）")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main())
