# Cloudflare Pages 自动部署参考

## 架构

```
本地站点目录 ──github_push.py(REST API)──▶ GitHub 仓库 main
                                              │ push 触发
                                              ▼
                              GitHub Actions: .github/workflows/deploy-pages.yml
                                              │ wrangler pages deploy dist
                                              ▼
                              Cloudflare Pages 项目 <project>
                                ├─ https://<project>.pages.dev
                                └─ 自定义域（用户自行在控制台绑定）
```

选择 GitHub Actions + wrangler 而不是 Pages 原生 Git 集成：原生集成需要在 Cloudflare 控制台用浏览器登录 GitHub App 授权，无法用 API 令牌自动化；Actions 方式只靠令牌即可跑通，且 push 即部署，满足「推 GitHub 后 Cloudflare 自动上线」。

## 需要用户提供什么

| 项 | 从哪里拿 | 权限 / 格式 |
|---|---|---|
| Cloudflare API 令牌 | 控制台右上角头像 → My Profile → API Tokens → Create Token → **Custom token** | 权限：`Account` → `Cloudflare Pages` → `Edit`（或模板 “Edit Cloudflare Workers” 不含 Pages，不要选错）。账户资源选自己的账户 |
| Account ID | 控制台账户主页右侧栏 / 任意域名的 Overview 页右下角 | 32 位十六进制 |
| Pages 项目名 | **问用户**（如用户无偏好，可按仓库名给建议） | 小写字母、数字、连字符；会成为 `<name>.pages.dev` |
| GitHub 仓库名 | **问用户**（owner/name 或只给 name，owner 用 token 所属账号） | 见 github-api.md |
| GitHub Token | 同上 | 需要 `repo` + `workflow`；写 Secrets 还需 `secrets` 写权限（经典 PAT 的 `repo` 已含） |

**不要**把令牌写进文件、提交内容、SKILL 说明或日志。只通过环境变量传入。用户若在聊天里贴过令牌，完成后提醒其去撤销并重新生成。

## 首次上线（新建项目）

```bash
# 1) 写入工作流（把 __PROJECT_NAME__ 换成用户确认的 Pages 项目名）
sed "s/__PROJECT_NAME__/<project>/g" assets/deploy-pages.yml > "<站点目录>/.github/workflows/deploy-pages.yml"

# 2) 推送站点到 GitHub（含 .github/workflows/deploy-pages.yml 与 .gitignore）
GITHUB_TOKEN=... python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --message "Initial site"

# 3) 建 Pages 项目 + 写 Secrets + 触发并等待部署
export CLOUDFLARE_ACCOUNT_ID=...
export CLOUDFLARE_API_TOKEN=...
python scripts/cf_setup.py --project <project> --repo <owner>/<name> --dispatch --wait
```

`cf_setup.py` 的行为：
1. `GET /accounts/{acct}/pages/projects/{project}`；不存在则 `POST /accounts/{acct}/pages/projects` `{name, production_branch: main}`（Pages 项目必须先存在，否则首次部署可能落到别的项目名或失败）。
2. 用仓库公钥加密写入两个 GitHub Actions Secret：`CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID`（libsodium sealed box；缺 PyNaCl 会自动 `pip install pynacl`）。
3. `--dispatch`：`POST /repos/{repo}/actions/workflows/deploy-pages.yml/dispatches {ref: main}`。
4. `--wait`：等**当前分支头提交**对应的那次运行结束（不会误认上一次成功的旧运行）；失败时打印失败作业与步骤名；成功输出 `https://<project>.pages.dev`。

> 首次 push 与 dispatch 二选一即可：push 本身就会触发。脚本里 `--dispatch` 适合「工作流已在仓库里，只想重跑一次」。

## 验收（必做）

1. Actions 结论 `success`（`cf_setup.py --wait` 或 `--inspect`）。
2. 访问 `https://<project>.pages.dev/` 返回 200，页面含预期内容；带 `?v=$(date +%s)` 绕过缓存复查。
3. 实际探测页面资源：
   ```bash
   curl -sS -o /dev/null -w "%{http_code}\n" https://<project>.pages.dev/
   curl -sS https://<project>.pages.dev/ | grep -o "<title>[^<]*</title>"
   ```
4. 若用户已绑自定义域（`https://www.xxx` 或根域），同样各测一次；根域与 `www` 是两条独立绑定，只绑 `www` 时根域打不开属于正常，告知用户。

## 后续每次修改的同步流程

1. 改本地站点目录 → `node scripts/responsive_check.js "<站点目录>"` 必须全 PASS。
2. `GITHUB_TOKEN=... python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --message "<改了什么>"`（push 自动触发部署）。
3. `python scripts/cf_setup.py --project <project> --repo <owner>/<name> --wait`（不加 `--dispatch`；只等待本次提交的运行，失败会自动列出失败步骤）。
4. 线上复查（带时间戳参数）；如有 WorkBuddy 托管副本，再同步托管副本。
5. 向用户汇报：提交号、部署结论、可访问链接（Cloudflare 默认域 + 自定义域 + 托管副本链接）。

## 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 部署成功但线上是旧内容 | 浏览器/边缘缓存 | 加 `?v=时间戳` 复查；必要时 Cloudflare 控制台 Purge Everything |
| `Authentication error [code: 10000]` / 403 | 令牌缺 Pages:Edit 或 Account ID 错 | 重建令牌勾选 `Account → Cloudflare Pages → Edit`，核对 Account ID |
| 首次部署报项目不存在 | 跳过了建项目步骤 | 先跑 `cf_setup.py`（不带 `--wait`），再重跑 |
| `pages.dev` 访问某子页 308 到无 `.html` 地址 | Pages 会做 clean URL 跳转（`/projects.html` → `/projects`） | 属正常行为；站内链接保持 `.html` 或以目录式链接为准，验收时跟随跳转 |
| 用户绑定了自定义域但打不开 | 只绑了 `www` 没绑根域，或 DNS 未生效 | 让用户在 Pages 项目 → Custom domains 里分别添加根域与 `www`；DNS 加 CNAME/A 记录 |
| 项目名被占用/不合法 | 全局唯一，`<name>.pages.dev` 被别人占用 | 换一个项目名，同步改工作流里的 `--project-name` |
| 工作流 404 | 仓库里没有 `.github/workflows/deploy-pages.yml`（未推送 / token 无 workflow scope） | 推上去；token 加 `workflow` scope |
| Actions 被禁用/无额度 | 账户限制 | 请用户在仓库 Actions 页启用；或退路：本地 `npx wrangler pages deploy <dir> --project-name <p> --branch main`（需 `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID` 环境变量） |

## 自定义域（由用户自己操作，不代做）

给用户的步骤：Cloudflare Dashboard → Workers & Pages → 选该项目 → **Custom domains** → Add a domain → 输入域名 → 若域名 DNS 托管在 Cloudflare 会自动建记录；否则按提示去域名商添加 CNAME 指向 `<project>.pages.dev`。根域与 `www` 分别添加。

## 回滚

Cloudflare 控制台 → 项目 → Deployments → 选历史部署 → Rollback；或把本地目录回退到旧版本后重新 `github_push.py`。
