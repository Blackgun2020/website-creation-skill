# GitHub REST API 推送参考

所有推送都由 `scripts/github_push.py` 完成。本文件说明它做了什么、出错时怎么查、以及需要手工操作时的等价 curl。

## 为什么不用 git push

在本机出现过：`git push` 走系统代理返回 502 / 连接被重置；Windows schannel 报证书吊销检查失败（需 `--ssl-no-revoke`）。Git Data API 走纯 HTTPS，且一次提交即可原子更新全部文件（含删除），比逐文件 Contents API 更稳、更快。

## 需要用户提供什么

| 项 | 说明 |
|---|---|
| GitHub Token | 经典 PAT：勾选 `repo` + `workflow`（推 `.github/workflows/` 必须有 `workflow`，否则 403 `refusing to allow ... workflow`）。或 Fine-grained PAT：目标仓库 `Contents: Read and write`、`Workflows: Read and write`、`Secrets: Read and write`（写 Actions Secrets 时需要） |
| 仓库 `owner/name` | **必须问用户**，不要自行假设。仓库不存在时脚本会自动新建（默认私有） |
| 分支 | 默认 `main` |

凭证处理：
- 只通过环境变量传 `GITHUB_TOKEN`，不写入任何文件、README、日志、提交内容。
- 用户曾在聊天中贴出 token：提醒验证后到 GitHub → Settings → Developer settings 撤销旧 token。

## 脚本内部步骤（github_push.py）

1. `GET /repos/{owner}/{name}`，404 则创建：`POST /user/repos`（owner 是个人账号）或 `POST /orgs/{owner}/repos`（组织），`auto_init: false`。
2. `GET /repos/{owner}/{name}/git/ref/heads/{branch}` → 分支头 commit；404 表示空仓库，走初始提交（`parents: []`，提交后 `POST /git/refs`）。
3. 读现有 commit 的 `tree.sha`，`GET /git/trees/{sha}?recursive=1` 找远端有而本地没有的文件 → 追加 `{path, sha: null}` 实现镜像式删除（`--no-delete` 关闭）。
4. 文本文件直接内联 `content` 放进 `POST /git/trees`；二进制文件先 `POST /git/blobs`（base64）拿 sha 再引用。统一 `mode: 100644`（Unix 下可执行文件 `100755`）。
5. `POST /git/commits`（带 `parents: [parent]`）。
6. `PATCH /git/refs/heads/{branch}` `{sha, force: true}` 更新分支（新建分支用 `POST /git/refs`）。

内置排除：`.git/`、`node_modules/`、`dist/`、`.workbuddy*/`、`.shots*/`、`*.genie`、`.DS_Store`、`Thumbs.db`、`.tmp*`、`__pycache__/`。`.gitignore`、`.github/` 会照常推送（站点需要 `.github/workflows/deploy-pages.yml` 才能自动部署）。

## 常用命令

```bash
# 预览将上传/排除哪些文件（不调用 API）
python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --dry-run

# 推送（token 放环境变量）
GITHUB_TOKEN=... python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> \
  --branch main --message "Update site"
```

Windows PowerShell：

```powershell
$env:GITHUB_TOKEN="..."
python scripts/github_push.py --dir "C:\path\site" --repo owner/name --message "Update site"
```

## 常见错误 → 处理

| 状态/信息 | 原因 | 处理 |
|---|---|---|
| 401 Bad credentials | token 错误/过期/已撤销 | 让用户重新生成；检查环境变量里没有多余空格或引号 |
| 403 `refusing to allow ... to create or update workflow` | token 无 `workflow` 权限 | 给 token 加 `workflow` scope，或新建带 `workflow` 的经典 PAT |
| 403 rate limit / Resource not accessible | 权限不足或限流 | 确认 `repo` 权限；等 1 分钟重试 |
| 404 on repo | 私有仓库且 token 无权访问 / 仓库名拼错 | 核对 `owner/name` 与 token 所属账号 |
| 409 Git Repository is empty | 对空仓库调用了 ref 接口 | 脚本已按 404 处理；若手工 curl 需用 Git Data API 建初始提交 |
| 422 Update is not a fast forward | 用普通 git push 与此前 API 提交分叉 | 统一用 API 推送；或本地 `git pull --rebase` 后再推 |
| 网络失败 / 502 / 超时 | 代理或网络拦截 | 脚本对 5xx/网络错误重试 3 次；仍失败则提示用户检查代理 |

## 手工查询（排查部署用）

```bash
# 最近一次 Actions 运行（curl 在 Windows 上需加 --ssl-no-revoke）
curl -sS --ssl-no-revoke -H "Authorization: Bearer $GITHUB_TOKEN" \
  "https://api.github.com/repos/<owner>/<name>/actions/workflows/deploy-pages.yml/runs?branch=main&per_page=1"

# 某次运行的作业与步骤
curl -sS --ssl-no-revoke -H "Authorization: Bearer $GITHUB_TOKEN" \
  "https://api.github.com/repos/<owner>/<name>/actions/runs/<run_id>/jobs"
```

Python 的 `urllib` 不受 schannel 吊销校验影响，可直接用 `scripts/cf_setup.py --inspect --project <p> --repo <owner>/<name>` 查看项目、最近运行与失败步骤。
