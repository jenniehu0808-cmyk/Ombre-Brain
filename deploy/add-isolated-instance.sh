#!/usr/bin/env bash
# ============================================================
# add-isolated-instance.sh
# 在同一台机器上，给另一个模型再起一份独立的 Ombre Brain 实例。
#
# 隔离方式（同上游 README「一个大脑多人共用（记忆隔离）」）：
#   每个使用者 = 一份独立实例 = 自己的数据目录 + 自己的端口。
#   新实例还有自己的 Dashboard 密码、自己的 MCP Token、自己的 Tunnel。
#
# 它会做的事：
#   1. 新建 <目录>/ombre-<名字>/（默认 /root/ombre-gpt），里面是一个独立的 compose 项目
#   2. 复用主库容器正在用的那份镜像（不 build、不 pull，所以两边版本一致）
#   3. 生成这份实例自己的密码和 Token，存进 <目录>/.env（权限 600，不打印到屏幕）
#   4. 把主库的模型设置（打标 / 向量化用的 key、地址、模型名）带过来，省得再填一遍
#   5. 可选：收下一个新的 Cloudflare Tunnel token（输入时不显示）
#   6. 启动，等它健康，打印一份不含任何密钥的小结
#
# 它不会做的事：
#   不停、不重启、不重建主库容器；不往主库目录里写任何东西；不 git pull；不拉镜像。
#   对主库只有读取：docker inspect，以及只读挂载它的 config.yaml。
#
# 用法：
#   bash add-isolated-instance.sh [名字] [端口]        默认：gpt 18002
#
# 可选环境变量：
#   MAIN_CONTAINER     主库容器名，默认 ombre-brain
#   INSTANCE_BASE_DIR  新实例放在哪个目录下，默认 /root
#   OWNER_NAME         Dashboard 顶部「记忆归属」徽标上的名字，默认取名字（gpt → GPT）
#   RESET_TUNNEL=1     重新输入 Tunnel token（覆盖这份实例已保存的那个）
#
# 可以重复运行：已有的密码、Token、配置都会保留，只补缺的部分。
# ============================================================
set -Eeuo pipefail

NAME="${1:-gpt}"
PORT="${2:-18002}"
MAIN="${MAIN_CONTAINER:-ombre-brain}"
BASE_DIR="${INSTANCE_BASE_DIR:-/root}"
VAULT_TARGET="/app/buckets"

say()  { printf '%s\n' "$*"; }
warn() { printf '! %s\n' "$*" >&2; }
die()  { printf 'x %s\n' "$*" >&2; exit 1; }
trap 'die "第 $LINENO 行出错，已停止。主库没有被改动。"' ERR

case "$NAME" in
    -h|--help) sed -n '2,32p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
esac

# ---------- 0. 参数检查 ----------
[[ "$NAME" =~ ^[a-z0-9][a-z0-9-]{0,19}$ ]] \
    || die "名字只能用小写字母、数字和连字符，最多 20 个字符：$NAME"
if ! [[ "$PORT" =~ ^[1-9][0-9]{3,4}$ ]] || (( PORT < 1024 || PORT > 65535 )); then
    die "端口要在 1024–65535 之间：$PORT"
fi
[[ "$BASE_DIR" = /* ]] || die "INSTANCE_BASE_DIR 要写绝对路径：$BASE_DIR"

DIR="${BASE_DIR%/}/ombre-$NAME"
CONTAINER="ombre-$NAME"
if [ -n "${OWNER_NAME:-}" ]; then
    OWNER_LABEL="$OWNER_NAME"
elif [ "$NAME" = "gpt" ]; then
    OWNER_LABEL="GPT"
else
    OWNER_LABEL="$NAME"
fi
case "$OWNER_LABEL" in
    *[\"\$\\]*) die "OWNER_NAME 里不要带双引号、美元符号或反斜杠" ;;
esac
[ "$CONTAINER" != "$MAIN" ] || die "新实例不能和主库容器同名：$MAIN"

# ---------- 1. 环境检查（对主库全部是只读） ----------
command -v docker >/dev/null 2>&1 || die "这台机器上没找到 docker"
docker compose version >/dev/null 2>&1 || die "没找到 docker compose（需要 v2，命令是 docker compose）"
docker info >/dev/null 2>&1 || die "连不上 docker（要用 root，或者有 docker 权限的用户来跑）"

[ "$(docker inspect -f '{{.State.Running}}' "$MAIN" 2>/dev/null || true)" = "true" ] \
    || die "主库容器 $MAIN 没在运行（先 docker ps 看看；容器名不同就用 MAIN_CONTAINER=名字）"

IMAGE_NAME="$(docker inspect -f '{{.Config.Image}}' "$MAIN")"
MAIN_IMAGE_ID="$(docker inspect -f '{{.Image}}' "$MAIN")"
[ -n "$MAIN_IMAGE_ID" ] || die "读不到主库容器的镜像 ID"
TAG_IMAGE_ID="$(docker image inspect -f '{{.Id}}' "$IMAGE_NAME" 2>/dev/null || true)"
if [ "$TAG_IMAGE_ID" = "$MAIN_IMAGE_ID" ]; then
    IMAGE_REF="$IMAGE_NAME"
else
    # 镜像名已经指向别的构建了：直接用主库容器正在跑的那一份，保证版本一致。
    IMAGE_REF="$MAIN_IMAGE_ID"
    warn "镜像名 $IMAGE_NAME 现在指向的不是主库正在运行的那份，改用主库正在运行的镜像 ID。"
fi

MAIN_VAULT="$(docker inspect -f "{{range .Mounts}}{{if eq .Destination \"$VAULT_TARGET\"}}{{.Source}}{{end}}{{end}}" "$MAIN")"
if [ -z "$MAIN_VAULT" ]; then
    warn "没在主库容器上找到 $VAULT_TARGET 的挂载，模型设置和 Tunnel 比对会跳过。"
elif [[ "$MAIN_VAULT" == *,* ]]; then
    warn "主库数据目录路径里有逗号，只读挂载会出错，模型设置和 Tunnel 比对会跳过。"
    MAIN_VAULT=""
fi

# 新实例的目录绝不能落在主库的数据目录里。
if [ -n "$MAIN_VAULT" ]; then
    case "$DIR/" in
        "${MAIN_VAULT%/}"/*) die "新实例目录 $DIR 在主库数据目录里面，换一个 INSTANCE_BASE_DIR。" ;;
    esac
fi

EXISTING=0
if docker inspect "$CONTAINER" >/dev/null 2>&1; then
    wd="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$CONTAINER" 2>/dev/null || true)"
    [ "$wd" = "$DIR" ] \
        || die "已经有一个叫 $CONTAINER 的容器，而且不是这个脚本在 $DIR 建的。换个名字再试。"
    EXISTING=1
fi

port_in_use() {
    if command -v ss >/dev/null 2>&1; then
        ss -Hltn "sport = :$1" 2>/dev/null | grep -q .
    else
        (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null
    fi
}
if [ "$EXISTING" = "0" ] && port_in_use "$PORT"; then
    die "端口 $PORT 已经有程序在用，换一个：bash $0 $NAME <别的端口>"
fi

say "主库容器    : $MAIN（只读，不改动）"
say "新实例      : $CONTAINER    目录 $DIR    端口 127.0.0.1:$PORT"
say ""

# ---------- 2. 目录与凭据 ----------
umask 077
mkdir -p "$DIR/buckets"

rand_hex() {
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -hex "$1"
    else
        head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'
    fi
}

if [ -f "$DIR/.env" ]; then
    CRED_STATE="沿用已有的（$DIR/.env）"
else
    {
        printf '# 这份实例自己的凭据。和主库的不同，也不要改成和主库一样。\n'
        printf '# 只在自己的屏幕上看，不要贴进任何聊天窗口。\n'
        printf "OMBRE_DASHBOARD_PASSWORD='%s'\n" "$(rand_hex 16)"
        printf "OMBRE_MCP_TOKEN='%s'\n" "$(rand_hex 32)"
    } > "$DIR/.env"
    CRED_STATE="新生成（$DIR/.env）"
fi
chmod 600 "$DIR/.env"

# ---------- 3. 从主库带过来的设置（模型 / Tunnel 出口参数；不含任何身份或凭据） ----------
INHERITED=()
if [ -f "$DIR/inherited.env" ]; then
    ENV_STATE="沿用已有的（$DIR/inherited.env）"
else
    {
        printf '# 从主库容器的环境变量带过来的模型 / Tunnel 出口设置（不含任何身份或凭据）。\n'
        printf '# 这里的值优先于 Dashboard 里填的；要改就改这里，然后在本目录执行 docker compose up -d。\n'
    } > "$DIR/inherited.env"
    while IFS= read -r line; do
        key="${line%%=*}"
        val="${line#*=}"
        case "$key" in
            OMBRE_COMPRESS_API_KEY|OMBRE_COMPRESS_BASE_URL|OMBRE_COMPRESS_MODEL) ;;
            OMBRE_COMPRESS_FORMAT|OMBRE_COMPRESS_API_FORMAT|OMBRE_COMPRESS_TIMEOUT_SECONDS) ;;
            OMBRE_EMBED_API_KEY|OMBRE_EMBED_BASE_URL|OMBRE_EMBED_MODEL) ;;
            OMBRE_EMBED_FORMAT|OMBRE_EMBED_TIMEOUT_SECONDS|OMBRE_EMBED_BACKEND) ;;
            OMBRE_API_KEY|OMBRE_BASE_URL) ;;
            OMBRE_TRUSTED_PROXY_CIDRS|TUNNEL_EDGE|TUNNEL_TRANSPORT_PROTOCOL|TZ) ;;
            *) continue ;;
        esac
        [ -n "$val" ] || continue
        if [[ "$val" == *"'"* ]]; then
            warn "跳过 $key：值里有单引号，之后在新实例的 Dashboard 里手动填。"
            continue
        fi
        printf "%s='%s'\n" "$key" "$val" >> "$DIR/inherited.env"
        INHERITED+=("$key")
    done < <(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$MAIN")
    if [ "${#INHERITED[@]}" -gt 0 ]; then
        ENV_STATE="从主库的环境变量带过来 ${#INHERITED[@]} 项：${INHERITED[*]}"
    else
        ENV_STATE="主库的环境变量里没有模型设置"
    fi
fi
chmod 600 "$DIR/inherited.env"

# 主库在 Dashboard 里保存的模型设置在它的 config.yaml 里：只读挂载进一个一次性容器，
# 只抄 dehydration / embedding / timezone 三项。鉴权、公网地址、同步之类的一概不带。
SEED_PY='
import os, sys, yaml
try:
    with open("/main-config.yaml", encoding="utf-8") as f:
        src = yaml.safe_load(f) or {}
except Exception as exc:
    print("unreadable:" + type(exc).__name__)
    sys.exit(3)
if not isinstance(src, dict):
    sys.exit(3)
out = {}
for key in ("dehydration", "embedding"):
    if isinstance(src.get(key), dict) and src[key]:
        out[key] = src[key]
if isinstance(src.get("timezone"), str) and src["timezone"].strip():
    out["timezone"] = src["timezone"]
if not out:
    sys.exit(4)
fd = os.open("/new/config.yaml", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "w", encoding="utf-8") as f:
    yaml.safe_dump(out, f, allow_unicode=True, sort_keys=False)
print(",".join(out))
'
if [ -e "$DIR/buckets/config.yaml" ]; then
    CONFIG_STATE="沿用已有的 config.yaml"
elif [ -n "$MAIN_VAULT" ] && [ -f "$MAIN_VAULT/config.yaml" ]; then
    if copied="$(docker run --rm --network none --entrypoint python \
            --mount "type=bind,source=$MAIN_VAULT/config.yaml,target=/main-config.yaml,readonly" \
            --mount "type=bind,source=$DIR/buckets,target=/new" \
            "$IMAGE_REF" -c "$SEED_PY" 2>/dev/null)"; then
        CONFIG_STATE="从主库的 config.yaml 带过来：$copied"
    else
        CONFIG_STATE="主库的 config.yaml 里没有可带的模型设置（或读取失败），已跳过"
    fi
else
    CONFIG_STATE="没找到主库的 config.yaml，已跳过"
fi

# ---------- 4. Tunnel token（可选） ----------
TUNNEL_FILE="$DIR/buckets/.tunnel_config.json"
TUNNEL_NEW=0

tunnel_id() {   # 从 token 里取出 tunnel 的 ID（token 是一段 base64 的 JSON）
    printf '%s' "$1" | tr '_-' '/+' | base64 -d 2>/dev/null | grep -oE '"t":"[^"]+"' | head -n1 || true
}
saved_token() { # 从一份 .tunnel_config.json 里取出 token，不打印到屏幕
    grep -oE '"token"[[:space:]]*:[[:space:]]*"[^"]+"' "$1" 2>/dev/null \
        | head -n1 | sed -E 's/^"token"[[:space:]]*:[[:space:]]*"//; s/"$//' || true
}

if [ -f "$TUNNEL_FILE" ] && [ "${RESET_TUNNEL:-0}" != "1" ]; then
    TUNNEL_STATE="已保存过 token（要换就加 RESET_TUNNEL=1 重跑）"
elif { : < /dev/tty; } 2>/dev/null; then
    say "Cloudflare Tunnel token（可选）"
    say "  要一个【新建的】tunnel，不能用主库那个：同一个 tunnel 接两份实例，"
    say "  请求会被随机分到两边，隔离就破了。"
    say "  粘贴 token 或者 Cloudflare 给的整条安装命令都行，输入不会显示。"
    say "  现在没有就直接回车，之后重跑这个脚本再补。"
    printf '> ' > /dev/tty
    raw=""
    IFS= read -rs raw < /dev/tty || raw=""
    printf '\n' > /dev/tty
    tok="$(printf '%s' "$raw" | grep -oE 'eyJ[A-Za-z0-9+/=_-]{20,}' | head -n1 || true)"
    raw=""
    if [ -z "$tok" ] && [ -f "$TUNNEL_FILE" ]; then
        TUNNEL_STATE="这次没输入新的，保留原来保存的 token"
    elif [ -z "$tok" ]; then
        TUNNEL_STATE="未配置（这次没输入，或者没认出以 eyJ 开头的 token）"
    else
        same=0
        if [ -n "$MAIN_VAULT" ] && [ -f "$MAIN_VAULT/.tunnel_config.json" ]; then
            main_tok="$(saved_token "$MAIN_VAULT/.tunnel_config.json")"
            if [ -n "$main_tok" ]; then
                new_id="$(tunnel_id "$tok")"
                main_id="$(tunnel_id "$main_tok")"
                if [ "$tok" = "$main_tok" ] || { [ -n "$new_id" ] && [ "$new_id" = "$main_id" ]; }; then
                    same=1
                fi
            fi
            main_tok=""
        fi
        if [ "$same" = "1" ]; then
            if [ -f "$TUNNEL_FILE" ]; then
                TUNNEL_STATE="这次贴的是主库正在用的那个 tunnel，没有采用；原来保存的 token 保留不变。"
            else
                TUNNEL_STATE="未配置：你贴的是主库正在用的那个 tunnel，没有保存。去 Cloudflare 新建一个再重跑。"
            fi
            warn "$TUNNEL_STATE"
        else
            printf '{"token": "%s", "auto_start": true}\n' "$tok" > "$TUNNEL_FILE"
            chmod 600 "$TUNNEL_FILE"
            TUNNEL_NEW=1
            TUNNEL_STATE="已保存，启动时自动连接"
        fi
        tok=""
    fi
else
    TUNNEL_STATE="未配置（当前不是交互终端，没法输入；之后重跑再补）"
fi

# ---------- 5. compose 文件 ----------
COMPOSE="$DIR/docker-compose.yml"
TMP_COMPOSE="$DIR/.docker-compose.yml.new"
cat > "$TMP_COMPOSE" <<EOF
# 由 add-isolated-instance.sh 生成："$NAME" 的独立 Ombre Brain 实例。
#   数据：./buckets    凭据：./.env    从主库带来的模型设置：./inherited.env
# 镜像就是主库容器（$MAIN）正在用的那一份，这里从不 build、从不 pull。
# 这个项目和主库的 compose 项目互不相干：在本目录里执行的 docker compose 命令只影响这一份。
services:
  $CONTAINER:
    image: "$IMAGE_REF"
    pull_policy: never
    container_name: $CONTAINER
    restart: unless-stopped
    # 内存真的不够时，让系统先收这一份，不动主库。
    oom_score_adj: 500
    ports:
      - "127.0.0.1:$PORT:8000"
    env_file:
      - ./inherited.env
    environment:
      OMBRE_TRANSPORT: streamable-http
      OMBRE_BIND_ADDRESS: 127.0.0.1
      OMBRE_ALLOW_INSECURE_MCP: "false"
      OMBRE_MCP_REQUIRE_AUTH: "true"
      # OAuth 和静态 Token 都接受：ChatGPT 这类走 OAuth，API / 自建前端走 Bearer Token。
      OMBRE_MCP_AUTH_MODE: hybrid
      OMBRE_MCP_TOKEN: \${OMBRE_MCP_TOKEN:?missing in .env}
      OMBRE_DASHBOARD_PASSWORD: \${OMBRE_DASHBOARD_PASSWORD:?missing in .env}
      OMBRE_CONFIG_PATH: $VAULT_TARGET/config.yaml
      OMBRE_OWNER_NAME: "$OWNER_LABEL"
      OMBRE_OWNER_COUNT: "2"
    volumes:
      - type: bind
        source: ./buckets
        target: $VAULT_TARGET
    logging:
      driver: json-file
      options:
        max-size: "10m"
        max-file: "3"
EOF
if [ -f "$COMPOSE" ] && ! cmp -s "$TMP_COMPOSE" "$COMPOSE"; then
    cp -p "$COMPOSE" "$COMPOSE.bak.$(date +%Y%m%d-%H%M%S)"
fi
mv -f "$TMP_COMPOSE" "$COMPOSE"
chmod 600 "$COMPOSE"

# ---------- 6. 启动 ----------
cd "$DIR"
# 接一个 cat：让 compose 输出朴素的逐行日志，而不是会刷屏的进度动画（失败照样会让脚本停下）。
docker compose up -d 2>&1 | cat
if [ "$EXISTING" = "1" ] && [ "$TUNNEL_NEW" = "1" ]; then
    # 已在运行的实例要重启一次才会读到新的 Tunnel token
    docker compose restart 2>&1 | cat
fi

say ""
say "等它启动（小机器第一次启动要一两分钟）…"
HEALTH=""
for _ in $(seq 1 48); do
    status="$(docker inspect -f '{{.State.Status}}' "$CONTAINER" 2>/dev/null || true)"
    if [ "$status" = "exited" ] || [ "$status" = "dead" ]; then
        break
    fi
    HEALTH="$(docker exec "$CONTAINER" python -c \
        "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=4).read().decode()[:200])" \
        2>/dev/null || true)"
    [ -z "$HEALTH" ] || break
    sleep 5
done

TUNNEL_PROC="-"
if [ -n "$HEALTH" ] && [ -f "$TUNNEL_FILE" ]; then
    TUNNEL_PROC="没看到 cloudflared 进程"
    for _ in 1 2 3 4 5 6; do
        if docker top "$CONTAINER" -eo pid,comm 2>/dev/null | grep -q cloudflared; then
            TUNNEL_PROC="cloudflared 已在容器里运行"
            break
        fi
        sleep 3
    done
fi

# 版本：运行代码在数据目录的 _app 里（热更新也写在那里），读不到就读镜像里的。
read_version() {    # $1 = 宿主机上的数据目录  $2 = 容器名
    local v=""
    if [ -n "$1" ] && [ -f "$1/_app/VERSION" ]; then
        v="$(tr -d '[:space:]' < "$1/_app/VERSION" 2>/dev/null || true)"
    fi
    if [ -z "$v" ] && [ "$2" != "$MAIN" ]; then
        v="$(docker exec "$2" cat /app/VERSION 2>/dev/null | tr -d '[:space:]' || true)"
    fi
    printf '%s' "${v:-未知}"
}
ver_lt() { [ "$1" != "$2" ] && [ "$(printf '%s\n%s\n' "$1" "$2" | sort -V | head -n1)" = "$1" ]; }
MAIN_VER="$(read_version "$MAIN_VAULT" "$MAIN")"
NEW_VER="$(read_version "$DIR/buckets" "$CONTAINER")"

# ---------- 7. 小结（不含任何密钥，可以整段贴给别人看） ----------
say ""
say "================ 小结（不含密钥） ================"
say "实例        : $CONTAINER"
say "目录        : $DIR"
say "本机地址    : http://127.0.0.1:$PORT"
say "镜像        : $IMAGE_NAME (${MAIN_IMAGE_ID:7:12})"
say "版本        : 主库 $MAIN_VER / 新实例 $NEW_VER"
say "凭据        : $CRED_STATE"
say "环境变量    : $ENV_STATE"
say "config.yaml : $CONFIG_STATE"
say "Tunnel token: $TUNNEL_STATE"
say "Tunnel 进程 : $TUNNEL_PROC"
if [ -n "$HEALTH" ]; then
    say "健康检查    : 通过  $HEALTH"
else
    say "健康检查    : 没通过（容器状态：$(docker inspect -f '{{.State.Status}} 重启 {{.RestartCount}} 次' "$CONTAINER" 2>/dev/null || echo 未知)）"
    say "------ 最近的日志 ------"
    docker logs --tail 25 "$CONTAINER" 2>&1 || true
    say "------------------------"
fi
say "内存        :"
docker stats --no-stream --format '{{.Name}}  {{.MemUsage}}' "$MAIN" "$CONTAINER" 2>/dev/null | sed 's/^/  /' || true
free -m 2>/dev/null | awk 'NR==2{printf "  整机可用 %s MiB / 共 %s MiB\n", $7, $2} NR==3{printf "  swap 已用 %s MiB / 共 %s MiB\n", $3, $2}' || true
say "=================================================="
say ""
say "密码和 Token 只在你自己的屏幕上看，不要贴进任何聊天窗口："
say "    cat $DIR/.env"
say ""
if [[ "$NEW_VER" =~ ^[0-9]+\.[0-9]+ ]] && ver_lt "$NEW_VER" "2.9.0"; then
    warn "新实例是 $NEW_VER，早于 2.9.0：这个版本还没有 OAuth + 静态 Token 共存，静态 Token 用不了，OAuth 可以。"
fi
if [ -n "$HEALTH" ]; then
    say "接下来（在 Cloudflare 的 tunnel 里）："
    say "  给这个新 tunnel 加一个 Public Hostname，Service 选 HTTP，URL 填 localhost:8000"
    say "  然后浏览器打开 https://<你起的域名>/health，看到 {\"status\":\"ok\"} 就通了。"
    say "  连接器地址是 https://<你起的域名>/mcp"
    say ""
fi
say "以后管这份实例（只影响它自己）： cd $DIR && docker compose ps | logs | restart | down"
say "它的记忆都在 $DIR/buckets，down 不会删数据。"
[ -n "$HEALTH" ] || exit 1
