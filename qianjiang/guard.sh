#!/usr/bin/env bash
# ============================================================
# 千江 · 全量快照 (guard.sh)
#
# GitHub 同步只带走记忆桶的 Markdown 和原文证据。这个脚本补上它不带的那
# 部分，给"升级"和"整机丢失"各留一条退路：
#
#   snapshot  在服务照常运行的情况下，给整个数据目录拍一份一致的快照：
#             - 每条记忆的经历账本  _ledger/
#             - 媒体附件            _media/
#             - 配置与凭据          config.yaml、OAuth 客户端与令牌、
#                                   Dashboard 密码哈希、隧道配置
#             - 向量库等 SQLite     用 SQLite 的在线备份接口取一致副本，
#                                   不直接拷正在写的数据库文件
#             - 正在运行的代码      _app/（可能是热更新过的版本）
#             同时给当前镜像打一个不会被重建覆盖的标签，作为回滚点。
#             可选 --encrypt-to <age 公钥>：快照用 age 加密。服务器上只放
#             公钥，私钥留在你自己手里，这台机器被拿走也解不开。
#
#   verify    校验一份快照：压缩包完整、逐文件 SHA-256 与清单一致、
#             每个 SQLite 文件通过 integrity_check。
#
#   restore-state
#             整机恢复时用：数据目录已经用 qianjiang.py restore 从 GitHub
#             备份恢复好之后，把快照里"同步不带的那部分"（账本、附件、
#             配置与凭据、向量库）补进去。不碰记忆桶，不覆盖已有文件。
#
#   list      列出已有的快照。
#
# 对线上实例是只读的，只有两个例外：在数据目录里临时放 SQLite 副本
# （.qj-snapshot-tmp，结束即清），以及给镜像多打一个标签。
# 不停服务、不重启、不改配置。
#
# 依赖：bash、docker、tar、gzip、sha256sum；加密时另需 age。
#
# 用法：
#   guard.sh snapshot [--container ombre-brain] [--dest /root/ombre-snapshots]
#                     [--encrypt-to age1...] [--keep N]
#   guard.sh verify --snapshot <快照目录> [--identity <age 私钥文件>]
#   guard.sh restore-state --snapshot <快照目录> --vault <数据目录> [--identity <age 私钥文件>]
#   guard.sh list [--dest /root/ombre-snapshots]
# ============================================================
set -euo pipefail

MODE="${1:-}"; [ $# -gt 0 ] && shift || true
CONTAINER="ombre-brain" DEST="/root/ombre-snapshots" RECIPIENT="" KEEP=0 SNAPSHOT="" IDENTITY="" VAULT=""
MOUNT_POINT="/app/buckets"
TMP_NAME=".qj-snapshot-tmp"
MARKER=".qj-snapshot"
# State for the exit handler of `snapshot` (globals: the trap outlives the function).
SNAP_TMP="" SNAP_OUT="" SNAP_DONE=0

snapshot_cleanup() {
  # Remove only what this run created.
  if [ -n "$SNAP_TMP" ] && [ -d "$SNAP_TMP" ]; then
    find "$SNAP_TMP" -depth -delete 2>/dev/null || true
  fi
  if [ "$SNAP_DONE" != "1" ] && [ -n "$SNAP_OUT" ] && [ -d "$SNAP_OUT" ]; then
    find "$SNAP_OUT" -depth -delete 2>/dev/null || true
    echo "guard: 快照未完成，已清理 $SNAP_OUT" >&2
  fi
}

usage() { sed -n '2,44p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 2; }
die() { echo "guard: $*" >&2; exit 1; }
say() { printf '%s\n' "$*"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --container) CONTAINER="${2:-}"; shift 2 ;;
    --dest) DEST="${2:-}"; shift 2 ;;
    --encrypt-to) RECIPIENT="${2:-}"; shift 2 ;;
    --keep) KEEP="${2:-0}"; shift 2 ;;
    --snapshot) SNAPSHOT="${2:-}"; shift 2 ;;
    --identity) IDENTITY="${2:-}"; shift 2 ;;
    --vault) VAULT="${2:-}"; shift 2 ;;
    -h|--help) usage ;;
    *) die "不认识的参数: $1" ;;
  esac
done

need() { command -v "$1" >/dev/null 2>&1 || die "找不到命令 $1"; }

# ------------------------------------------------------------
do_list() {
  [ -d "$DEST" ] || { say "还没有快照（$DEST 不存在）"; return 0; }
  local found=0 dir
  for dir in "$DEST"/*/; do
    [ -f "${dir}${MARKER}" ] || continue
    found=1
    local size="?" archive="(没有压缩包)"
    size="$(du -sh "$dir" 2>/dev/null | cut -f1)"
    if [ -f "${dir}vault.tar.gz.age" ]; then archive="vault.tar.gz.age"; elif [ -f "${dir}vault.tar.gz" ]; then archive="vault.tar.gz"; fi
    say "$(basename "$dir")  ${size}  $(grep -m1 '^version=' "${dir}SNAPSHOT.txt" 2>/dev/null || true)  ${archive}"
  done
  [ "$found" = "1" ] || say "还没有快照（$DEST 下没有带标记的目录）"
}

# ------------------------------------------------------------
do_verify() {
  [ -n "$SNAPSHOT" ] && [ -f "$SNAPSHOT/$MARKER" ] || die "需要 --snapshot <快照目录>（里面应当有 $MARKER）"
  need tar; need sha256sum
  local archive="$SNAPSHOT/vault.tar.gz" work
  (cd "$SNAPSHOT" && sha256sum --status -c ARCHIVE.sha256) || die "压缩包与 ARCHIVE.sha256 不符（文件损坏或被改动）"
  work="$(mktemp -d "${TMPDIR:-/tmp}/qj-verify.XXXXXX")"
  # shellcheck disable=SC2064
  trap "find '$work' -depth -delete 2>/dev/null || true" EXIT
  if [ -f "$SNAPSHOT/vault.tar.gz.age" ]; then
    need age
    [ -n "$IDENTITY" ] && [ -f "$IDENTITY" ] || die "这份快照是加密的，校验需要 --identity <age 私钥文件>"
    age -d -i "$IDENTITY" -o "$work/vault.tar.gz" "$SNAPSHOT/vault.tar.gz.age" || die "解密失败（私钥不对，或文件损坏）"
    archive="$work/vault.tar.gz"
  fi
  [ -f "$archive" ] || die "快照里没有 vault.tar.gz"
  mkdir "$work/vault"
  tar -xzf "$archive" -C "$work/vault" || die "压缩包解不开"
  (cd "$work/vault" && sha256sum --status -c "$SNAPSHOT/MANIFEST.sha256") || die "有文件与清单的 SHA-256 不符"
  local total buckets
  total="$(wc -l < "$SNAPSHOT/MANIFEST.sha256")"
  buckets="$(grep -c -E '  \./(permanent|dynamic|archive|feel|plans|letters)/.*\.md$' "$SNAPSHOT/MANIFEST.sha256" || true)"
  say "压缩包完整，${total} 个文件逐个校验通过（其中记忆桶 ${buckets} 个）"
  # SQLite integrity: use any python3 on this machine, else skip with a note.
  local dbs
  dbs="$(cd "$work/vault" && find . -path ./_app -prune -o -type f \( -name '*.db' -o -name '*.sqlite3' -o -name '*.sqlite' \) -print)"
  if [ -n "$dbs" ] && command -v python3 >/dev/null 2>&1; then
    (cd "$work/vault" && printf '%s\n' "$dbs" | python3 -c '
import sqlite3, sys
bad = 0
for line in sys.stdin:
    path = line.strip()
    if not path: continue
    try:
        result = sqlite3.connect(f"file:{path}?mode=ro", uri=True).execute("PRAGMA integrity_check").fetchone()[0]
    except Exception as exc:
        result = f"unreadable: {exc}"
    print(f"  SQLite {path}: {result}")
    bad += result != "ok"
sys.exit(1 if bad else 0)
') || die "有 SQLite 文件没通过完整性检查"
  elif [ -n "$dbs" ]; then
    say "（这台机器没有 python3，跳过了 SQLite 完整性检查）"
  fi
  say "结论 通过"
}

# ------------------------------------------------------------
do_restore_state() {
  [ -n "$SNAPSHOT" ] && [ -f "$SNAPSHOT/$MARKER" ] || die "需要 --snapshot <快照目录>（里面应当有 $MARKER）"
  [ -n "$VAULT" ] && [ -d "$VAULT" ] || die "需要 --vault <已经从 GitHub 备份恢复好的数据目录>"
  need tar; need sha256sum
  local name has_buckets=0
  for name in permanent dynamic archive feel plans letters; do
    [ -d "$VAULT/$name" ] && has_buckets=1
  done
  [ "$has_buckets" = "1" ] || die "$VAULT 里没有记忆桶目录。先用 qianjiang.py restore 恢复记忆，再补状态。"
  (cd "$SNAPSHOT" && sha256sum --status -c ARCHIVE.sha256) || die "压缩包与 ARCHIVE.sha256 不符（文件损坏或被改动）"
  local archive="$SNAPSHOT/vault.tar.gz" work=""
  if [ -f "$SNAPSHOT/vault.tar.gz.age" ]; then
    need age
    [ -n "$IDENTITY" ] && [ -f "$IDENTITY" ] || die "这份快照是加密的，需要 --identity <age 私钥文件>"
    work="$(mktemp -d "${TMPDIR:-/tmp}/qj-state.XXXXXX")"
    # shellcheck disable=SC2064
    trap "find '$work' -depth -delete 2>/dev/null || true" EXIT
    age -d -i "$IDENTITY" -o "$work/vault.tar.gz" "$SNAPSHOT/vault.tar.gz.age" || die "解密失败（私钥不对，或文件损坏）"
    archive="$work/vault.tar.gz"
  fi
  # Memories come from the GitHub backup (newer, and free of stale paths); the code
  # comes from the image. Everything else comes from the snapshot — unless a file of
  # that name already exists, which is kept.
  local before after
  before="$(find "$VAULT" -type f | wc -l)"
  tar -xzf "$archive" -C "$VAULT" --skip-old-files \
    --exclude=./permanent --exclude=./dynamic --exclude=./archive --exclude=./feel \
    --exclude=./plans --exclude=./letters --exclude=./_sources --exclude=./_app \
    --exclude="./$TMP_NAME" || die "从快照取出状态文件失败"
  after="$(find "$VAULT" -type f | wc -l)"
  say "已补入 $((after - before)) 个状态文件（账本、配置与凭据、向量库等）；已有的同名文件保持不动"
  say "快照版本 $(grep -m1 '^version=' "$SNAPSHOT/SNAPSHOT.txt" | cut -d= -f2)；请用同一版本的服务启动这个数据目录"
}

# ------------------------------------------------------------
do_snapshot() {
  need docker; need tar; need gzip; need sha256sum
  [ -z "$RECIPIENT" ] || need age
  case "$KEEP" in ''|*[!0-9]*) die "--keep 需要一个非负整数" ;; esac
  [ "$(docker inspect -f '{{.State.Running}}' "$CONTAINER" 2>/dev/null)" = "true" ] \
    || die "容器 $CONTAINER 没在运行（用 --container 指定名字）"

  local vault image_id image_name project workdir compose_files version stamp out
  vault="$(docker inspect -f "{{range .Mounts}}{{if eq .Destination \"$MOUNT_POINT\"}}{{.Source}}{{end}}{{end}}" "$CONTAINER")"
  [ -n "$vault" ] && [ -d "$vault" ] || die "找不到容器挂在 $MOUNT_POINT 上的数据目录"
  image_id="$(docker inspect -f '{{.Image}}' "$CONTAINER")"
  image_name="$(docker inspect -f '{{.Config.Image}}' "$CONTAINER")"
  project="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' "$CONTAINER" 2>/dev/null || true)"
  workdir="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' "$CONTAINER" 2>/dev/null || true)"
  compose_files="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' "$CONTAINER" 2>/dev/null || true)"
  version="$(docker exec "$CONTAINER" python -c "import urllib.request,json; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/api/version',timeout=5)).get('version',''))" 2>/dev/null || true)"
  # The container may run code from the data volume (_app, written by Dashboard hot
  # updates) that is newer than the image it was started from.
  local image_version app_version
  image_version="$(docker exec "$CONTAINER" cat /app/VERSION 2>/dev/null | tr -d '[:space:]' || true)"
  app_version="$(tr -d '[:space:]' < "$vault/_app/VERSION" 2>/dev/null || true)"

  stamp="$(date -u +%Y%m%d-%H%M%S)"
  out="$DEST/$stamp"
  mkdir -p "$DEST"; chmod 700 "$DEST"
  [ ! -e "$out" ] || die "快照目录已存在: $out"
  mkdir "$out"; chmod 700 "$out"
  local tmp="$vault/$TMP_NAME"
  [ ! -e "$tmp" ] || die "数据目录里残留着 $TMP_NAME（上一次快照没收尾？）。确认无用后手动删掉再来。"

  SNAP_TMP="$tmp" SNAP_OUT="$out" SNAP_DONE=0
  trap snapshot_cleanup EXIT
  trap 'exit 130' INT TERM

  say "数据目录  $vault"
  say "运行版本  ${version:-未知}   镜像 ${image_name} (${image_id#sha256:})"
  local hot_updated=0
  if [ -n "$app_version" ] && [ -n "$image_version" ] && [ "$app_version" != "$image_version" ]; then
    hot_updated=1
    say "注意      运行的是热更新过的代码（${app_version}），镜像里烤的是 ${image_version}；回滚时要连同 _app 一起恢复"
  fi

  # 1) Pin the running image so a rebuild cannot orphan it.
  local repo tag_ref
  repo="$(printf '%s' "${image_name%%:*}" | tr -c 'a-zA-Z0-9._/-' '-' | tr '[:upper:]' '[:lower:]')"
  tag_ref="qj-rollback/${repo##*/}:$stamp"
  docker tag "$image_id" "$tag_ref"
  say "回滚镜像  $tag_ref"

  # 2) Consistent copies of every SQLite database, taken inside the container
  #    with the online backup API (safe while the server keeps writing).
  local db_list rel count=0
  db_list="$(cd "$vault" && find . -path ./_app -prune -o -path "./$TMP_NAME" -prune -o -type f \
      \( -name '*.db' -o -name '*.sqlite3' -o -name '*.sqlite' \) -print | sed 's|^\./||')"
  mkdir "$tmp"
  local excludes="$out/.excludes"
  : > "$excludes"
  printf './%s\n' "$TMP_NAME" >> "$excludes"
  while IFS= read -r rel; do
    [ -n "$rel" ] || continue
    printf './%s\n./%s-wal\n./%s-shm\n./%s-journal\n' "$rel" "$rel" "$rel" "$rel" >> "$excludes"
    if docker exec -i "$CONTAINER" python - "$MOUNT_POINT/$rel" "$MOUNT_POINT/$TMP_NAME/$rel" <<'PY'
import os, sqlite3, sys
src, dst = sys.argv[1], sys.argv[2]
os.makedirs(os.path.dirname(dst), exist_ok=True)
source = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=60)
target = sqlite3.connect(dst)
with target:
    source.backup(target)
target.close(); source.close()
check = sqlite3.connect(dst).execute("PRAGMA integrity_check").fetchone()[0]
sys.exit(0 if check == "ok" else 3)
PY
    then
      count=$((count + 1))
    else
      # Not a readable SQLite file: fall back to a plain copy and say so.
      mkdir -p "$(dirname "$tmp/$rel")"
      cp -p "$vault/$rel" "$tmp/$rel"
      say "注意      $rel 无法用在线备份接口读取，已按普通文件拷贝"
    fi
  done <<EOF
$db_list
EOF
  say "SQLite    ${count} 个数据库已取一致副本"

  # 3) Everything else, straight from the vault. Markdown and JSON state are written
  #    atomically by the server, so a file is either its old or its new version.
  local attempt
  for attempt in 1 2 3; do
    if tar -C "$vault" --exclude-from="$excludes" -cf "$out/vault.tar" . 2>"$out/.tar.err"; then
      break
    fi
    grep -q "file changed as we read it\|File removed before we read it" "$out/.tar.err" \
      || { cat "$out/.tar.err" >&2; die "打包数据目录失败"; }
    [ "$attempt" -lt 3 ] || say "注意      打包期间仍有文件在变化（服务正在写入），已保留最后一次结果"
    sleep 2
  done
  tar -C "$tmp" -rf "$out/vault.tar" .
  find "$tmp" -depth -delete
  rm -f "$out/.excludes" "$out/.tar.err"

  # 4) Manifest of what is inside, then compress.
  mkdir "$out/.check"
  tar -xf "$out/vault.tar" -C "$out/.check"
  (cd "$out/.check" && find . -type f -print0 | sort -z | xargs -0 sha256sum) > "$out/MANIFEST.sha256"
  local files buckets ledger
  files="$(wc -l < "$out/MANIFEST.sha256")"
  buckets="$(grep -c -E '  \./(permanent|dynamic|archive|feel|plans|letters)/.*\.md$' "$out/MANIFEST.sha256" || true)"
  ledger="$(grep -c -E '  \./_ledger/' "$out/MANIFEST.sha256" || true)"
  find "$out/.check" -depth -delete
  gzip -9 "$out/vault.tar"

  # 5) Optional encryption to a public key; the plaintext archive does not stay behind.
  local archive="vault.tar.gz"
  if [ -n "$RECIPIENT" ]; then
    age -r "$RECIPIENT" -o "$out/vault.tar.gz.age" "$out/vault.tar.gz" || die "age 加密失败（公钥格式不对？）"
    rm -f "$out/vault.tar.gz"
    archive="vault.tar.gz.age"
  fi
  (cd "$out" && sha256sum "$archive" > ARCHIVE.sha256)
  chmod 600 "$out/$archive"

  # 6) Human-readable record. Names only — no keys, tokens or passwords.
  {
    echo "taken_at_utc=$stamp"
    echo "version=${version:-unknown}"
    echo "image_version=${image_version:-unknown}"
    echo "runtime_code_version=${app_version:-none}"
    echo "container=$CONTAINER"
    echo "image_name=$image_name"
    echo "image_id=$image_id"
    echo "rollback_image=$tag_ref"
    echo "vault=$vault"
    echo "compose_project=$project"
    echo "compose_working_dir=$workdir"
    echo "compose_files=$compose_files"
    echo "archive=$archive"
    echo "encrypted=$([ -n "$RECIPIENT" ] && echo yes || echo no)"
    echo "files=$files"
    echo "buckets=$buckets"
    echo "ledger_files=$ledger"
  } > "$out/SNAPSHOT.txt"
  : > "$out/$MARKER"
  SNAP_DONE=1

  say "快照      $out/$archive  （$(du -h "$out/$archive" | cut -f1)，${files} 个文件，记忆桶 ${buckets} 个，账本文件 ${ledger} 个）"

  # 7) Retention: only directories this tool created, oldest first.
  if [ "$KEEP" -gt 0 ]; then
    # Snapshot directories are named by UTC timestamp, so the glob is already oldest-first.
    local -a mine=()
    local dir
    for dir in "$DEST"/*/; do
      [ -f "${dir}${MARKER}" ] && mine+=("$dir")
    done
    local excess=$(( ${#mine[@]} - KEEP )) index
    for (( index = 0; index < excess; index++ )); do
      find "${mine[$index]}" -depth -delete && say "已清理旧快照 $(basename "${mine[$index]}")"
    done
  fi

  local compose_cmd="docker compose"
  [ -z "$compose_files" ] || compose_cmd="docker compose -f $compose_files"
  local hot_steps=""
  if [ "$hot_updated" = "1" ]; then
    hot_steps="   mv $vault/_app $vault/_app.aside-\$(date -u +%Y%m%d-%H%M%S)   # 运行代码是热更新版，必须一起退
   tar -xzf $out/vault.tar.gz -C $vault ./_app
"
  fi
  cat <<EOF

── 如果升级后要退回来（只在需要时做；数据目录不用动也能退）
   cd ${workdir:-<compose 所在目录>}
   $compose_cmd down
   docker tag $tag_ref $image_name
${hot_steps}   $compose_cmd up -d            # 不要加 --build，否则又会按新源码重建

── 如果连数据也要退回这一刻（会丢掉快照之后新写的记忆，先想清楚）
   $compose_cmd down
   mv $vault ${vault}.aside-\$(date -u +%Y%m%d-%H%M%S)   # 挪开，不删
   mkdir $vault && tar -xzf $out/vault.tar.gz -C $vault   # 加密快照先用 age -d 解开
   $compose_cmd up -d
EOF
}

case "$MODE" in
  snapshot) do_snapshot ;;
  verify) do_verify ;;
  restore-state) do_restore_state ;;
  list) do_list ;;
  *) usage ;;
esac
