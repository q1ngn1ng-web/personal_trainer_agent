# 20261206 · chore · 公开仓改名 personal_trainer_agent——重命名而非删除重建，旧仓腾名，同步 11-23 之后的代码

## 变更摘要

- 公开仓 **`q1ngn1ng-web/trainer` 改名为 `q1ngn1ng-web/personal_trainer_agent`**
  （<https://github.com/q1ngn1ng-web/personal_trainer_agent>）。用的是 GitHub 的重命名，不是删除重建：
  全新历史（`main`）、简介、话题标签、MIT 识别、Issues 开关都原样保留；旧地址 `q1ngn1ng-web/trainer`
  的 API 调用与 git 访问自动跳转到新名字（`ls-remote` 已实测），网页跳转依据 GitHub 文档。
- 旧的 `personal_trainer_agent`（完整历史，含个人材料）先改名为 `personal_trainer_agent-legacy` 腾出名字。
  作者 2026-12-06 拍板：腾名之后删除旧仓。删除需要 `delete_repo` 权限，`gh` 令牌没有；
  本记录成文时旧仓仍在，待作者删除。
- 开发仓 `origin` 改指旧仓的新名字；同步工作副本 `/tmp/trainer-public` 的 `origin` 改指公开仓的新名字。
- README 中英两版各 3 处（HTTPS 克隆地址、`cd` 目录名、SSH 地址）换成新仓库名。
- 同步：11-23 那次导出之后的本地提交，按白名单导出并推送到公开仓。

## 为什么改名而不是删除重建

- 公开仓里已经是审过的干净历史，改名后原样保留；删除重建要重新导出、重新推送、重做隐私扫描。
- 改名后旧地址继续可用，删除重建则已发出的链接全部 404。
- 旧仓上没有任何本地没有的内容（只有 `master` 一个分支，且是本地历史的祖先；无 Pages、Release、
  wiki 内容、PR），删除不丢东西。

## 顺序：开发仓的 origin 必须先改，再给公开仓改名

改名前开发仓的 `origin` 是 `…/personal_trainer_agent.git`。公开仓一旦占用这个名字，这个地址就会解析到
公开仓——并行会话照常执行一次 `git push origin master`，带个人材料的完整历史就进了公开仓。所以顺序是：

1. 旧仓改名 `personal_trainer_agent-legacy`（此时旧地址仍自动跳转到它，推送不受影响）；
2. 开发仓 `origin` 改指 `…/personal_trainer_agent-legacy.git`，`git ls-remote` 确认对端仍是旧仓的 `master`；
3. 公开仓 `trainer` 改名 `personal_trainer_agent`；
4. `/tmp/trainer-public` 的 `origin` 改指新名字。

## 导出清单与排除项

- 导出清单改为 **"顶层全部条目减去 `.codegraph`、`data`"**。11-24 记录里的手写清单漏了 `README.en.md`
  （当时是单独加进公开仓的），照抄会把英文版 README 从公开仓删掉。
- 文件级排除项不变：`workspace/面试/`、`workspace/prompts/`、`AUDIT-BRIEF.md`、`SUMMARY-*.md`、
  含真实作答的 4 个判分一致性标注文件。
- **行级打码（本次新增）**：`src/db/migrate.py` 的 `_SEED_PROMOTE_EMAIL` 在公开副本里是占位邮箱
  `admin@example.com`。开发仓里这个常量是作者本人的登录邮箱（11-29 数据修正迁移用）。推送前向作者
  确认能否公开，未获答复，先不公开；作者确认后，去掉同步流程里的那一步 `sed` 即可恢复。
  该常量只在 `migrate.py` 内部使用，占位不影响测试；这段修正只在检测到演示种子账号占位的库上才执行
  （`_needs_seed_role_fix`，全新库返回 False）。
- 导出差异（不含本记录与两处 README 改动）：新增 74、修改 28、删除 1（`web/src/theme.ts`），共 102 个文件。

## 推送前的隐私扫描

| 类别 | 变更文件中的结果 |
| --- | --- |
| API key 形态、GitHub 令牌、JWT、Bearer 头、私钥块、智谱形态密钥、长十六进制串 | 0 处 |
| 真实登录口令、会话 Cookie 值、手机号、身份证号 | 0 处 |
| 真实账号邮箱 | 1 处（`migrate.py`，已打码）；其余邮箱均为 `example.com` / `company.com` 夹具 |
| IPv4 | 0 处 |
| 图片、PDF、数据库、`.env`、Office 文档 | 0 个 |
| 带引号的口令赋值 | 26 处，取值全是 `password8`、`user-key-1234` 这类夹具 |
| 账号名（q1ng / q2ng / q3ng） | 30 处，沿用 11-23 的口径：本身公开 |
| 模型 key 尾号 | 1 处 4 位打码 hint（`20261129_feat_runtime-model-config.md`） |

11-23 之后没有新增截图，四张界面截图未变。开发仓里并行会话的 3 个未提交改动不在导出范围内。

## 遗留问题

- **旧仓删除后，开发仓没有远程备份**（本记录成文时本地比旧仓多 48 个未推送的提交），并行会话的
  `git push origin master` 会失败，直到配好新的远程。建议另建一个私有仓做开发历史的备份，
  或按待拍板 0.7 把公开仓变成唯一开发主仓。
- 待拍板 0.7（开发主仓与公开仓的关系）仍然开放；`oss-release-gate/tasks.md` 0.7 的说明里还写着旧名字
  `q1ngn1ng-web/trainer`，是 11-24 的历史陈述，未改。
- `oss-release-gate` 任务 2.12（导出与扫描固化成脚本）仍未做：本次的导出和扫描仍是临时命令，扫描脚本在
  `/tmp/trainer-scan/scan.sh`，重启即失。类别见上表。
- `migrate.py` 里写死实例账号本身是代码问题（实例相关的数据修正进了产品代码），打码只是公开侧的临时处理。

## 手动同步流程（地址已更新）

```bash
REPO=/home/ubuntu/py_code/personal_trainer_agent; EXP=/tmp/trainer-public
[ "$(git -C "$EXP" remote get-url origin)" = "git@github.com:q1ngn1ng-web/personal_trainer_agent.git" ] || exit 1
cd "$EXP" && find . -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
mapfile -t TOP < <(git -C "$REPO" -c core.quotepath=false ls-tree --name-only HEAD | grep -v -x -E '\.codegraph|data')
(cd "$REPO" && git -c core.quotepath=false archive HEAD "${TOP[@]}" | tar -x -C "$EXP")
rm -rf "$EXP/workspace/面试" "$EXP/workspace/prompts" "$EXP/workspace/AUDIT-BRIEF.md" $EXP/workspace/SUMMARY-*.md
rm -f "$EXP"/workspace/evidence/判分一致性标注-{工作表.csv,工作表-真实数据.csv,人工填写.md,练习集.md}
sed -i -E 's/^(_SEED_PROMOTE_EMAIL = )".*"/\1"admin@example.com"  # 公开副本占位/' "$EXP/src/db/migrate.py"
grep -q '_SEED_PROMOTE_EMAIL = "admin@example.com"' "$EXP/src/db/migrate.py" || { echo "打码未生效，停下"; exit 1; }
git -C "$EXP" add -A && git -C "$EXP" -c core.quotepath=false status --short   # 先看 diff，再按上表类别做隐私扫描
git -C "$EXP" -c user.name=q1ngn1ng-web \
  -c user.email=298600735+q1ngn1ng-web@users.noreply.github.com commit -m "<同步说明>"
git -C "$EXP" push origin main
```

`/tmp/trainer-public` 不存在时（重启后会消失），先
`git clone git@github.com:q1ngn1ng-web/personal_trainer_agent.git /tmp/trainer-public` 再执行。
**禁止**把开发仓的完整历史直接 push 到公开仓。

## 踩坑

- `gh` 令牌的 scope 是 `repo`、`gist`、`read:org`，没有 `delete_repo`，`gh repo delete` 用不了；
  补授权要走 `gh auth refresh -s delete_repo` 的浏览器确认，没有替作者发起。
- `docs.github.com` 在本机直连超时，改名跳转行为的官方说明是换抓取工具才取到的。
- 导出流程里的手写清单会悄悄过时（漏 `README.en.md`）；清单要从 `git ls-tree` 推导，别手抄。
