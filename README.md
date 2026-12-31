# website-creation-skill

> 一句话让 AI 从零做一个网站并上线：**建站 → 对照修改 → 手机/平板/电脑三端自适应 → 推 GitHub → Cloudflare Pages 自动部署 → 后续修改一键同步**。

一个通用 Agent Skill（`SKILL.md` + 3 个零依赖脚本 + 3 份参考文档 + 1 个 GitHub Actions 模板），适用于 **WorkBuddy / CodeBuddy** 等支持 `SKILL.md` 的智能体运行环境。不绑定任何网站主题：个人主页、作品集、产品/活动落地页、企业官网、博客、文档站、工具页都能用。

## 这个技能能做什么

- **从零建站**：确认需求与页面结构后，直接写出纯静态站点（HTML + CSS + JS，无构建步骤、无外部依赖），带设计令牌、响应式布局、入场/悬停/滚动动效。
- **对照修改**：无头浏览器按 4 档视口（1440 / 1024 / 768 / 390）实测横向溢出、坏图、JS 报错，并输出全页截图供肉眼核对；改完再验。
- **三端自适应**：手机 / 平板 / 电脑的断点规则、触屏反馈、导航折叠、宽表格滚动、`100dvh` 首屏等硬规则内置在参考文档与自检脚本里。
- **GitHub 自动建仓推送**：通过 GitHub REST API 镜像推送（新建仓库、二进制文件、删除远端多余文件），不依赖本机 `git push`。
- **Cloudflare Pages 自动部署**：自动创建 Pages 项目、写入 Actions Secrets、触发 `deploy-pages.yml`，等待 **当前提交** 对应的运行结束并报告失败步骤。
- **后续同步**：以后每次改内容，按固定五步把改动同步到 GitHub → Cloudflare → 线上，并复核真实 URL。
- **安全**：所有 token 只从环境变量读取，绝不写入文件或提交。

## 流程一览

| 阶段 | 做什么 | 过关条件 |
|---|---|---|
| 0 | 需求确认：站点类型、页面、内容来源、风格方向；**询问 GitHub 仓库名与 Cloudflare Pages 项目名** | 名称与凭证来源明确，短方案获确认 |
| 1 | 从零搭建纯静态站点 | 本地可打开，自检脚本全 PASS |
| 2 | 截图对照 + 多轮改稿（只改点名的部分） | 用户认可 |
| 3 | 发布前终检（链接、占位符、残留内容、隐私） | 清单全过 |
| 4 | 推送 GitHub（`github_push.py`） | 输出 commit 与提交链接 |
| 5 | 新建 Cloudflare Pages 项目并自动部署（`cf_setup.py`） | Actions 结论 success，线上 200 |
| 6 | （可选）同步 WorkBuddy 托管副本 | 托管链接可访问 |
| 7 | 后续修改同步五步 | GitHub / Cloudflare / 线上一致 |

## 目录结构

```
website-creation-skill/
├─ SKILL.md                         技能主文件（流程 0–7、命令、安全红线）
├─ README.md
├─ LICENSE                          MIT
├─ assets/
│  └─ deploy-pages.yml              GitHub Actions 模板（__PROJECT_NAME__ 占位符）
├─ references/
│  ├─ design-and-responsive.md      设计令牌与风格预设、响应式规则、动效避坑、验收闭环
│  ├─ github-api.md                 token 权限、推送步骤、错误对照表、排查命令
│  └─ cloudflare-pages.md           token 权限、首次上线、验收、自定义域、回滚
└─ scripts/
   ├─ responsive_check.js           多视口响应式自检 + 全页截图（零依赖，Node ≥ 22）
   ├─ github_push.py                GitHub REST API 镜像推送
   └─ cf_setup.py                   建 Pages 项目 + 写 Secrets + 触发/等待部署
```

## 安装

把本仓库克隆到 Agent 的用户级技能目录（目录名建议与技能一致）：

**macOS / Linux**

```bash
git clone https://github.com/Blackgun2020/website-creation-skill.git ~/.workbuddy/skills/website-creation-skill
```

**Windows（PowerShell）**

```powershell
git clone https://github.com/Blackgun2020/website-creation-skill.git "$env:USERPROFILE\.workbuddy\skills\website-creation-skill"
```

也可以直接下载仓库 ZIP，解压到 `~/.workbuddy/skills/website-creation-skill`（或 `~/.codebuddy/skills/website-creation-skill`，取决于你的运行环境）。重启/新开对话后生效。

## 使用

直接描述你要做的网站即可触发，或点名技能：

```
用 website-creation-skill 帮我做一个咖啡店官网并上线，GitHub 仓库叫 my-cafe，Cloudflare 项目叫 my-cafe-site
```

```
用 website-creation-skill 做一个作品集落地页，风格极简黑白，部署好后把线上链接发我
```

技能会先问清站点目标、页面清单、文案来源与风格，并**询问 GitHub 仓库名和 Cloudflare Pages 项目名**；之后自动完成建站、三端自检、推送、部署。后续说「把首屏标题改大一点，然后同步线上」即可走同步五步。

## 前置要求

| 项 | 要求 | 用途 |
|---|---|---|
| Node.js | ≥ 22（内置 `WebSocket` / `fetch`） | `responsive_check.js` |
| 浏览器 | 本机装有 Edge / Chrome / Chromium（自动查找，或 `--browser` 指定） | 无头自检与截图 |
| Python | ≥ 3.9（仅标准库即可运行推送脚本） | `github_push.py` / `cf_setup.py` |
| PyNaCl | `pip install pynacl`（缺失时 `cf_setup.py` 会自动尝试安装） | 加密写入 GitHub Actions Secrets |

## 凭证与权限

只通过环境变量传入，**不要**写进任何文件：

| 环境变量 | 需要什么 | 权限 |
|---|---|---|
| `GITHUB_TOKEN` | GitHub 经典 PAT | `repo` + `workflow`（推工作流文件必需），写 Secrets 需 `repo` 的完整权限 |
| `CLOUDFLARE_API_TOKEN` | Cloudflare Custom API Token | `Account` → `Cloudflare Pages` → `Edit` |
| `CLOUDFLARE_ACCOUNT_ID` | Cloudflare 账户 ID（控制台账户主页右侧） | — |

自定义域由用户在 Cloudflare 控制台 → Workers & Pages → 项目 → Custom domains 自行绑定，技能不代改 DNS。

## 脚本速查

```bash
# 响应式自检 + 截图（默认检查目录下全部 .html，4 档视口）
node scripts/responsive_check.js "<站点目录>" --shots "<输出目录>"
node scripts/responsive_check.js "<站点目录>" --pages index.html --viewports 390x844,1440x900

# 推送 GitHub（先 --dry-run 看清单）
python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --dry-run
python scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --message "Update site"

# 新建 Cloudflare Pages 项目 + 写 Secrets + 触发并等待部署
python scripts/cf_setup.py --project <project> --repo <owner>/<name> --dispatch --wait
# 后续修改：只等本次提交的部署结果 / 只查状态
python scripts/cf_setup.py --project <project> --repo <owner>/<name> --wait
python scripts/cf_setup.py --project <project> --repo <owner>/<name> --inspect
```

## 为什么用 GitHub Actions + wrangler 而不是 Pages 原生 Git 集成

Pages 原生 Git 集成需要在 Cloudflare 控制台用浏览器 OAuth 授权 GitHub App，无法用 API 令牌自动化；仓库里的 `deploy-pages.yml` 用 `cloudflare/wrangler-action`，只需两个 Secret，push 即部署，全程可自动化。

## 贡献

- 发现问题或想要新能力（新站点类型、新部署目标、新设计预设）：直接开 Issue 或 PR。
- 改动脚本后请保持「零依赖、仅标准库」原则；改动 `SKILL.md` 请保持阶段编号与速查表同步。

## License

[MIT](./LICENSE) © 2026 Blackgun2020
