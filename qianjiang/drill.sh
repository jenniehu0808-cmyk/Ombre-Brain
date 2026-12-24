#!/usr/bin/env bash
# ============================================================
# 千江 · 演练 (drill.sh)
#
# 两种演练，都只动临时目录和临时容器，绝不碰线上实例和备份仓库：
#
#   restore  恢复演练：体检备份 → 按清单恢复成全新 vault → 用指定版本的
#            镜像把它启动起来 → 通过 MCP 清点它记得什么 → 核对"光是启动
#            和读取"有没有改动任何桶。
#
#   oauth    授权延续性：旧版本以 OAuth 模式启动，走完一次真实的客户端
#            授权；换成新版本后检查旧凭据还认不认——也就是升级之后，已经
#            连上的连接器要不要重新登录。
#
#   upgrade  升级预演：先用旧版本镜像启动恢复出的 vault，清点；停掉；
#            换新版本镜像启动同一个 vault，清点；比对升级前后每个桶的
#            正文和元数据；再让新版本做一轮带标记的测试写入，看它往盘上
#            写了什么；最后换回旧版本启动，确认用过之后还退得回去。
#
# 演练容器的隔离：
#   - 不给任何 API key，不给隧道 token；
#   - 接在 Docker 的 internal 网络上，物理上出不了网；
#   - 探针也在同一个 internal 网络里跑，宿主机不开端口。
#
# 依赖：bash、docker。镜像需要事先从上游源码构建好，例如：
#   git clone https://github.com/P0luz/Ombre-Brain && cd Ombre-Brain
#   git checkout <与线上一致的提交> && docker build -t ob:2.11.0 .
#
# 用法：
#   drill.sh restore --backup <备份克隆> --image ob:2.11.0 [--reference live.json]
#   drill.sh upgrade --backup <备份克隆> --from-image ob:2.11.0 --to-image ob:3.6.14
#   drill.sh oauth   --backup <备份克隆> --from-image ob:2.11.0 --to-image ob:3.6.14
#   通用选项：--workdir <目录> 指定工作目录；--keep 结束后保留工作目录
# ============================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="${1:-}"; [ $# -gt 0 ] && shift || true
BACKUP="" IMAGE="" FROM_IMAGE="" TO_IMAGE="" WORKDIR="" REFERENCE="" KEEP=0 PREFIX="ombre"
BOOT_TIMEOUT="${QJ_BOOT_TIMEOUT:-180}"

usage() { sed -n '2,37p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2; }
die() { echo "drill: $*" >&2; exit 2; }

while [ $# -gt 0 ]; do
  case "$1" in
    --backup) BACKUP="${2:-}"; shift 2 ;;
    --image) IMAGE="${2:-}"; shift 2 ;;
    --from-image) FROM_IMAGE="${2:-}"; shift 2 ;;
    --to-image) TO_IMAGE="${2:-}"; shift 2 ;;
    --workdir) WORKDIR="${2:-}"; shift 2 ;;
    --reference) REFERENCE="${2:-}"; shift 2 ;;
    --prefix) PREFIX="${2:-}"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    -h|--help) usage ;;
    *) die "不认识的参数: $1" ;;
  esac
done

case "$MODE" in
  restore) [ -n "$IMAGE" ] || die "restore 需要 --image" ; FROM_IMAGE="$IMAGE" ;;
  upgrade|oauth) [ -n "$FROM_IMAGE" ] && [ -n "$TO_IMAGE" ] || die "$MODE 需要 --from-image 和 --to-image" ;;
  *) usage ;;
esac
[ -n "$BACKUP" ] && [ -d "$BACKUP" ] || die "需要 --backup <备份仓库的本地克隆目录>"
command -v docker >/dev/null || die "找不到 docker"
docker info >/dev/null 2>&1 || die "docker 守护进程没在运行"
for img in "$FROM_IMAGE" ${TO_IMAGE:+"$TO_IMAGE"}; do
  docker image inspect "$img" >/dev/null 2>&1 || die "本地没有镜像 $img（先从上游源码 docker build）"
done
BACKUP="$(cd "$BACKUP" && pwd)"
if [ -n "$REFERENCE" ]; then
  [ -f "$REFERENCE" ] || die "参照清点表不存在: $REFERENCE"
  REFERENCE="$(cd "$(dirname "$REFERENCE")" && pwd)/$(basename "$REFERENCE")"
fi

RUN_ID="qj$$"
NET="${RUN_ID}-net"
SERVER="${RUN_ID}-ob"
if [ -z "$WORKDIR" ]; then
  WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/qianjiang-drill.XXXXXX")"
else
  mkdir -p "$WORKDIR"; WORKDIR="$(cd "$WORKDIR" && pwd)"
  [ -z "$(ls -A "$WORKDIR")" ] || die "工作目录必须是空的: $WORKDIR"
fi
FAILED=0

cleanup() {
  local code=$?
  docker rm -f "$SERVER" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  if [ "$KEEP" = "1" ]; then
    echo "工作目录保留在 $WORKDIR（里面有恢复出的记忆，用完请删掉）"
  else
    # Files were written by root inside containers; remove them the same way.
    docker run --rm -v "$WORKDIR":/work --entrypoint sh "$FROM_IMAGE" -c 'rm -rf /work/* /work/.[!.]* 2>/dev/null' >/dev/null 2>&1 || true
    rmdir "$WORKDIR" 2>/dev/null || true
  fi
  exit "$code"
}
trap cleanup EXIT
trap 'exit 130' INT TERM

step() { printf '\n── %s\n' "$*"; }

# Run one of the qianjiang tools inside a throwaway container (no network at all).
tool() {
  local script="$1"; shift
  docker run --rm --network none \
    -v "$HERE":/qj:ro -v "$BACKUP":/backup:ro -v "$WORKDIR":/work \
    ${REFERENCE:+-v "$REFERENCE":/reference.json:ro} \
    --entrypoint python "$FROM_IMAGE" "/qj/$script" "$@"
}

# Run the MCP probe on the internal network, next to the server.
probe() {
  docker run --rm --network "$NET" \
    -v "$HERE":/qj:ro -v "$WORKDIR":/work \
    ${REFERENCE:+-v "$REFERENCE":/reference.json:ro} \
    --entrypoint python "$FROM_IMAGE" /qj/mcp_probe.py "$@"
}

AUTH_MODE="token"   # "token" for probe-driven drills, "oauth" for the carry-over test

start_server() {
  local image="$1"
  local -a auth=(-e OMBRE_MCP_AUTH_MODE=token -e OMBRE_MCP_TOKEN="$(cat "$WORKDIR/.token")")
  if [ "$AUTH_MODE" = "oauth" ]; then
    auth=(-e OMBRE_MCP_AUTH_MODE=oauth -e OMBRE_MCP_REQUIRE_AUTH=true)
  fi
  docker rm -f "$SERVER" >/dev/null 2>&1 || true
  docker run -d --name "$SERVER" --network "$NET" --network-alias ob \
    -e OMBRE_TRANSPORT=streamable-http \
    -e OMBRE_CONFIG_PATH=/app/buckets/config.yaml \
    "${auth[@]}" \
    -e OMBRE_DASHBOARD_PASSWORD="$(cat "$WORKDIR/.dashboard")" \
    -v "$HERE":/qj:ro -v "$WORKDIR":/work \
    -v "$WORKDIR/vault":/app/buckets "$image" >/dev/null
  local waited=0
  until docker exec "$SERVER" python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3).status==200 else 1)" >/dev/null 2>&1; do
    if [ "$(docker inspect -f '{{.State.Running}}' "$SERVER" 2>/dev/null)" != "true" ]; then
      echo "容器启动后退出了，最后的日志："; docker logs --tail 40 "$SERVER" 2>&1 | sed 's/^/    /'
      return 1
    fi
    waited=$((waited + 2))
    if [ "$waited" -ge "$BOOT_TIMEOUT" ]; then
      echo "等了 ${BOOT_TIMEOUT}s 仍未就绪，最后的日志："; docker logs --tail 40 "$SERVER" 2>&1 | sed 's/^/    /'
      return 1
    fi
    sleep 2
  done
  local version
  version="$(docker exec "$SERVER" python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8000/api/version',timeout=3).read().decode())" 2>/dev/null || true)"
  echo "已启动 $image  ${version}  （${waited}s）"
}

stop_server() {
  local label="$1"
  docker stop -t 20 "$SERVER" >/dev/null 2>&1 || true
  docker logs "$SERVER" > "$WORKDIR/log-$label.txt" 2>&1 || true
  docker rm -f "$SERVER" >/dev/null 2>&1 || true
}

log_problems() {
  # Surface error-level lines from a saved server log, without dumping memory text.
  local label="$1" file="$WORKDIR/log-$1.txt" count
  count="$(grep -c -E ' (ERROR|CRITICAL): |Traceback \(most recent call last\)' "$file" 2>/dev/null || true)"
  echo "服务日志（$label）中的错误行: ${count:-0}"
  if [ "${count:-0}" != "0" ]; then
    grep -E ' (ERROR|CRITICAL): |Traceback \(most recent call last\)' "$file" | cut -c1-160 | head -10 | sed 's/^/    /'
  fi
}

run() { "$@" || FAILED=1; }

# ------------------------------------------------------------
step "1/ 体检备份"
tool qianjiang.py audit --backup /backup --prefix "$PREFIX" || die "备份没通过体检，演练中止"

step "2/ 按清单恢复成全新 vault"
tool qianjiang.py restore --backup /backup --prefix "$PREFIX" --target /work/vault | tail -3
[ -d "$WORKDIR/vault" ] || die "恢复没有产出 vault 目录"
docker run --rm --network none -v "$WORKDIR":/work --entrypoint python "$FROM_IMAGE" -c "
import secrets, os
for name in ('.token', '.dashboard'):
    path = '/work/' + name
    with open(path, 'w') as handle: handle.write(secrets.token_urlsafe(32))
    os.chmod(path, 0o600)
"
tool qianjiang.py fingerprint --vault /work/vault --out /work/fp-0-restored.json

docker network create --internal "$NET" >/dev/null

if [ "$MODE" = "restore" ]; then
  step "3/ 用 $IMAGE 启动恢复出的 vault（无密钥、无外网）"
  start_server "$IMAGE" || die "实例起不来"

  step "4/ 通过 MCP 清点它记得什么"
  run probe inventory --url http://ob:8000/mcp --token-file /work/.token --out /work/inventory.json \
      ${REFERENCE:+--reference /reference.json}
  if [ -n "$REFERENCE" ]; then
    step "5/ 与参照清点表（线上实例）对账"
    run probe compare /reference.json /work/inventory.json
  fi
  stop_server restored
  log_problems restored

  step "6/ 启动和读取有没有改动任何桶"
  tool qianjiang.py fingerprint --vault /work/vault --out /work/fp-1-after-boot.json >/dev/null
  run tool qianjiang.py diff /work/fp-0-restored.json /work/fp-1-after-boot.json
elif [ "$MODE" = "oauth" ]; then
  AUTH_MODE="oauth"
  step "3/ 旧版本 $FROM_IMAGE 以 OAuth 模式启动，走一次真实的客户端授权"
  start_server "$FROM_IMAGE" || die "旧版本实例起不来"
  docker exec "$SERVER" python /qj/oauth_carryover.py acquire \
      --password-file /work/.dashboard --out /work/oauth-state.json || die "旧版本上的 OAuth 授权没走通"
  stop_server old-oauth
  log_problems old-oauth

  step "4/ 换成新版本 $TO_IMAGE：升级前的凭据还认不认"
  if start_server "$TO_IMAGE"; then
    run docker exec "$SERVER" python /qj/oauth_carryover.py check --state /work/oauth-state.json
    stop_server new-oauth
    log_problems new-oauth
  else
    echo "✗ 新版本以 OAuth 模式起不来。"; stop_server new-oauth; FAILED=1
  fi
else
  step "3/ 旧版本 $FROM_IMAGE 启动，清点"
  start_server "$FROM_IMAGE" || die "旧版本实例起不来"
  run probe inventory --url http://ob:8000/mcp --token-file /work/.token --out /work/inventory-old.json
  stop_server old
  log_problems old
  tool qianjiang.py fingerprint --vault /work/vault --out /work/fp-1-before-upgrade.json >/dev/null

  step "4/ 换成新版本 $TO_IMAGE，在同一个 vault 上启动"
  if start_server "$TO_IMAGE"; then
    run probe inventory --url http://ob:8000/mcp --token-file /work/.token --out /work/inventory-new.json
    stop_server new
    log_problems new
    tool qianjiang.py fingerprint --vault /work/vault --out /work/fp-2-after-upgrade.json >/dev/null

    step "5/ 升级前后：每个桶的正文和元数据"
    run tool qianjiang.py diff /work/fp-1-before-upgrade.json /work/fp-2-after-upgrade.json

    step "6/ 升级前后：MCP 看到的记忆"
    run probe compare /work/inventory-old.json /work/inventory-new.json

    step "7/ 在新版本上像平时那样用一轮（带标记的测试写入、检索、修改）"
    if start_server "$TO_IMAGE"; then
      run probe exercise --url http://ob:8000/mcp --token-file /work/.token --out /work/exercise.json
      run probe inventory --url http://ob:8000/mcp --token-file /work/.token --out /work/inventory-new-used.json
      stop_server new-used
      log_problems new-used
      tool qianjiang.py fingerprint --vault /work/vault --out /work/fp-3-after-use.json >/dev/null
      echo "新版本在使用过程中对磁盘上的桶做了什么："
      run tool qianjiang.py diff /work/fp-2-after-upgrade.json /work/fp-3-after-use.json
    else
      echo "✗ 新版本第二次启动失败。"; stop_server new-used; FAILED=1
    fi

    step "8/ 退路：用过之后，换回旧版本 $FROM_IMAGE 再启动"
    if start_server "$FROM_IMAGE"; then
      run probe inventory --url http://ob:8000/mcp --token-file /work/.token --out /work/inventory-back.json
      stop_server back
      log_problems back
      echo "旧版本读新版本用过的库（含新版本写入的测试桶）："
      run probe compare /work/inventory-new-used.json /work/inventory-back.json
    else
      echo "✗ 新版本用过的 vault 上，旧版本起不来：升级之后退不回去，升级前必须有备份。"
      FAILED=1
    fi
  else
    echo "✗ 新版本在这个 vault 上起不来。"
    stop_server new
    FAILED=1
  fi
fi

step "结论"
if [ "$FAILED" = "0" ]; then
  echo "演练通过。"
else
  echo "演练发现了需要人看的问题，见上面带 ✗ 的行。"
fi
exit "$FAILED"
