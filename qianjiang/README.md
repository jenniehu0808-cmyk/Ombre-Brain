# 千江 · Ombre Brain 的备份体检、恢复演练与升级预演

> 千江有水千江月。月亮只有一个，倒影多存几条江。

Ombre Brain 自带 GitHub 同步，会定时把记忆桶推到一个私有仓库。这是一份真正的异地备份，但有三件事它不会替你做：

1. **证明它能用。** 没恢复过的备份只是愿望。
2. **断了会喊。** 同步用的令牌会过期，服务器会悄悄停，备份不会自己报警。
3. **带走全部状态。** 它只带记忆桶的 Markdown 和原文证据。

千江补的就是这三件。它不替代上游的同步，也不碰线上实例。

## GitHub 同步带什么，不带什么

| 数据 | 在备份里 | 丢了能否再生 |
|---|---|---|
| 记忆桶 `permanent/ dynamic/ archive/ feel/ plans/ letters/` 下的 `.md` | ✅ | — |
| 原文证据 `_sources/*.source` | ✅ | — |
| 每条记忆的经历账本 `_ledger/`（足迹"创建 → 更新×2"的来源） | ❌ | **不能**。恢复后足迹全部变回"已留下" |
| 媒体附件 `_media/` | ❌ | **不能** |
| 向量库 `embeddings.db` | ❌ | 能，重新跑一遍 embedding（要花 API 调用和时间） |
| `config.yaml`、OAuth 客户端与令牌、Dashboard 密码、隧道配置 | ❌ | 能，但要重新填 key、重设密码、重连隧道、各连接器重新授权 |

另外要知道：同步用的是累积式 Git Tree，桶被**改名、归档、删除**之后，旧路径上的文件会一直留在仓库里。清单 `_ombre_backup_manifest.json` 才是"这一刻库里到底有什么"的唯一依据。**不要 `git clone` 之后把整个目录拷回数据目录**——那会把已经归档、改名、删除的旧版本一起复活，还会造出重复的桶 ID。上游 Dashboard 里的"从 GitHub 恢复"会按清单过滤；手动恢复请用下面的 `restore`。

## 四件工具

| 文件 | 做什么 | 依赖 |
|---|---|---|
| `qianjiang.py` | 体检备份、按清单恢复、回到历史时间点、给数据目录拍指纹并比对 | Python 3 标准库（有 PyYAML 时多查两项） |
| `drill.sh` + `mcp_probe.py` + `oauth_carryover.py` | 恢复演练、升级预演、授权延续性测试 | bash、docker |
| `guard.sh` | 在线全量快照（含同步不带的那些）、钉住回滚镜像、可选加密 | bash、docker、tar；加密需要 `age` |
| `backup-watch.yml` | 放进备份仓库的 GitHub Actions：每次同步后体检，断更时报警 | 无 |

### 1. 体检与恢复：`qianjiang.py`

```bash
git clone <你的备份仓库> backup          # 需要完整历史时再 git fetch --unshallow

python3 qianjiang.py audit   --backup backup                        # 只读体检
python3 qianjiang.py audit   --backup backup --max-age-hours 13     # 顺便检查有没有断更
python3 qianjiang.py restore --backup backup --target ./vault       # 恢复成一个全新的数据目录
python3 qianjiang.py restore --backup backup --target ./vault-1201 --at "2026-12-01"   # 回到那天
```

- `audit` 检查：清单自洽、每个文件的大小和 SHA-256、桶 ID 是否重复、frontmatter 能否解析、原文证据是否齐全且文件名与内容哈希一致、有多少僵尸文件、有没有桶引用了不在备份里的媒体附件。
- `restore` 只写清单里的文件，逐个校验，全部通过才落盘；目标必须不存在或为空，**绝不覆盖现有的库**；中途失败不会留下半个目录。
- `--at` / `--commit`：备份仓库的每一次同步都是一个提交，所以它同时是一台时间机器。想看某条记忆被改写之前的样子，或者要回到一次误操作之前，用这个。

### 2. 演练：`drill.sh`

演练容器不给任何 API key，接在 Docker 的 internal 网络上（物理上出不了网），探针也在那个网络里跑，宿主机不开端口。结束后临时目录自动清掉。

镜像要先从上游源码构建。和线上一致的版本、想升到的版本各建一个：

```bash
git clone https://github.com/P0luz/Ombre-Brain upstream && cd upstream
git checkout <与线上一致的提交> && docker build -t ob:current .
git checkout main                 && docker build -t ob:target  .
```

```bash
./drill.sh restore --backup backup --image ob:current
./drill.sh upgrade --backup backup --from-image ob:current --to-image ob:target
./drill.sh oauth   --backup backup --from-image ob:current --to-image ob:target
```

- **restore**：体检 → 恢复 → 启动 → 通过 MCP 清点（各类桶数量、全部桶 ID、服务端自己报的正文哈希）→ 确认"只是启动和读取"没有改动任何桶。加 `--reference <清点表>` 可以和另一份清点表（比如从线上实例誊下来的）逐桶对账。
- **upgrade**：旧版本启动清点 → 换新版本启动同一个数据目录 → 比对每个桶的正文和每个元数据字段 → 新版本做一轮带"千江演练"标记的测试写入 → 换回旧版本，确认用过之后还退得回去。
- **oauth**：旧版本上走完一次真实的客户端授权（动态注册、PKCE、换 token），换新版本后检查旧 token 和 refresh token 是否还认——也就是升级后连接器要不要重新登录。

对账里有一个细节：2.x 的 `breath()` 把会随时间变化的权重标签也算进了正文哈希。探针会剥掉标签只比正文，并且先用服务端自己的哈希验证"剥得对"，验证不过的条目直接丢弃，不会被报成差异。

### 3. 全量快照：`guard.sh`（在服务器上跑）

```bash
./guard.sh snapshot                                   # 默认容器 ombre-brain，存到 /root/ombre-snapshots
./guard.sh snapshot --encrypt-to age1……                # 用 age 公钥加密
./guard.sh verify --snapshot /root/ombre-snapshots/<时间戳>   [--identity 私钥文件]
./guard.sh restore-state --snapshot <快照> --vault <数据目录>   # 整机恢复时补状态，见下
./guard.sh list
```

- 服务不停、不重启。SQLite 用在线备份接口取一致副本，不直接拷正在写的数据库。
- 快照里有 GitHub 同步不带的全部东西：`_ledger/`、`_media/`、配置与凭据、向量库、正在运行的代码 `_app/`。
- 同时给当前镜像打一个 `qj-rollback/…:<时间戳>` 标签，重建镜像也覆盖不掉它。结束时打印出按你这台机器的实际路径写好的回滚命令。
- 如果运行的是 Dashboard 热更新过的代码（和镜像里烤的版本不一样），它会指出来，并把"连 `_app` 一起退"的步骤加进回滚命令。
- 加密用的是公钥：**服务器上只放公钥，私钥留在你自己的密码管理器里**。快照里有 API key 和令牌，要拷到别处保存就一定加密。

### 4. 断更报警：`backup-watch.yml`

把它复制到**备份仓库**的 `.github/workflows/backup-watch.yml`。每次同步后体检一遍；每 6 小时看一次最近同步的时间，超过 `MAX_AGE_HOURS`（默认 13，对应 6 小时一次的同步连续错过两次）就让运行失败，GitHub 会发邮件给仓库主人。同步不会动前缀目录以外的文件，所以放进去之后它会一直在。

## 三个场景

**平时。** 装上 `backup-watch.yml`。想起来的时候跑一次 `drill.sh restore`。

**服务器没了。**
1. 新机器上按上游文档部署同一个版本，先不要启动。
2. `git clone` 备份仓库，`qianjiang.py restore --target <数据目录>`。
3. 如果手里有 `guard.sh` 的快照：`guard.sh restore-state --snapshot <快照> --vault <数据目录>`。记忆以 GitHub 备份为准（更新，也没有僵尸文件），快照只补账本、附件、配置与凭据、向量库，已有的文件一个不覆盖。
4. 启动。有快照的话到这里就齐了；没有快照，就在 Dashboard 里重新填模型 key、设密码、接隧道、补跑向量，各连接器重新授权（足迹历史找不回来）。
5. 用 `pulse` 看各类桶的数量对不对。

**升级之前。**
1. `guard.sh snapshot`（要带出服务器就加 `--encrypt-to`）。
2. 可选但建议：拿备份的克隆跑一遍 `drill.sh upgrade` 和 `drill.sh oauth`，用自己的数据看新版本的反应。
3. 升级。出问题就照快照打印的命令退回去。

## 升级预演看的是什么，不看什么

`upgrade` 能证明的：新版本启动和正常使用不会改写、移动、丢失已有的桶；旧版本读得懂新版本写过的库；OAuth 凭据延续。

它证明不了的：**行为变化**。新版本的工具面和习惯可能不一样，这些要读上游的 CHANGELOG。跨大版本时探针会把"哪些工具没了、多了、参数或描述变了"列出来，作为该去读哪几节的线索。

## 隐私

- 所有工具只落盘 ID、计数和哈希。指纹文件里没有正文，也没有字段的值。
- 演练会在本机临时目录里放一份恢复出的记忆，结束即清（`--keep` 时会提醒你自己删）。
- 这个目录里的测试全部使用合成数据。

## 测试

```bash
pip install pytest pyyaml
python -m pytest qianjiang/tests -q
```
