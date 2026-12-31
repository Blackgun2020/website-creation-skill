---
name: web-launch-pipeline
description: 从零创建任意全新网站并上线分享的全流程技能，不限定站点主题与内容来源。覆盖需求确认与信息架构、从零编写响应式网站（个人主页、作品集、产品/活动落地页、企业官网、博客、文档站、工具页等）、截图对照与多轮改稿、手机/平板/电脑三端自适应自检、经 GitHub REST API 推送仓库、通过 GitHub Actions 连接 Cloudflare Pages 新建项目并自动部署（GitHub 仓库名与 Cloudflare 项目名先询问用户）、以及后续每次修改同步更新 GitHub 与 Cloudflare 线上站点。当用户提出「做一个网站/个人网站/落地页并上线分享」「从零建站」「上传到 GitHub 再部署到 Cloudflare」「部署到 Cloudflare Pages」「改完网页后同步到 GitHub 和 Cloudflare」「更新线上网站」等需求时使用本技能。
agent_created: true
---

# 从零建站到双端上线流水线（web-launch-pipeline）

## 定位

从零创建一个**任意全新网站**，做完对照修改与三端适配后，推送到 GitHub，再由 GitHub 自动部署到 Cloudflare Pages；此后每次改动都按同一流程同步线上。

- 不预设网站类型、不预设内容来源：用户给资料（文档、PDF、图片、旧网页、口述要点）就用资料；没有资料就按用户需求起草文案，只把必须由用户确认的事实（联系方式、价格、日期、地址、真实数据）留成显眼的 `〔待确认〕` 占位并在交付时列出。
- 不把流程绑定到任何具体项目、行业或模板；`references/design-and-responsive.md` 里的设计令牌只是默认风格预设，按用户要求替换。
- 默认交付**纯静态站点**（HTML/CSS/JS，无构建步骤），可直接放 Cloudflare Pages。若需求涉及表单收集、登录、数据库、支付等后端能力，先告知 Cloudflare Pages 只能托管静态文件，给出选项（第三方表单服务 / Cloudflare Functions / 外部 API / WorkBuddy 云服务），确认后再调整方案。

## 常见站点类型与结构（起点，不是限制）

| 类型 | 常见页面 | 核心结构 |
|---|---|---|
| 个人主页 / 作品集 | `index.html` + `works.html`（或 `projects.html`） | 首屏个人定位 → 关于 → 能力/服务 → 作品/项目（可加数据可视化）→ 经历 → 联系方式 |
| 产品 / 活动落地页 | 单页 `index.html` | 首屏价值主张 + 主 CTA → 痛点/卖点 → 功能/流程 → 证明（数据、案例、评价）→ FAQ → 行动号召（表单纯静态可外链第三方） |
| 企业 / 工作室 / 门店官网 | `index.html`、`about.html`、`services.html`、`contact.html` | 品牌首屏 → 业务范围 → 案例 → 团队/资质 → 联系与地址（可嵌地图静态图） |
| 博客 / 资讯 / 文档站 | `index.html` + 文章列表 + 详情页（或单页聚合） | 头部导航 → 分类/标签 → 列表卡片 → 正文排版 → 上下篇/目录 |
| 工具 / 数据展示页 | 单页或 `index.html` + `app.html` | 输入/筛选区 → 结果区 → 图表（内联 SVG / Canvas / 纯 CSS）→ 说明 |
| 多页通用站 | 3–6 个 `.html` | 统一 header/footer、当前页高亮、`index.html#anchor` 跨页锚点 |

## 流程总览

| 阶段 | 做什么 | 过关条件 |
|---|---|---|
| 0 | 需求确认：类型、页面、内容、风格、**GitHub 仓库名**、**Cloudflare 项目名**、托管副本需求 | 名称与凭证来源明确，短方案已获用户确认 |
| 1 | 从零搭建站点（`references/design-and-responsive.md`） | 页面能本地打开，四档视口脚本全 PASS |
| 2 | 截图对照 + 用户反馈多轮修改 | 用户认可；改动只限点名的部分 |
| 3 | 发布前终检（内容、链接、占位符、隐私） | 清单全过 |
| 4 | 推送到 GitHub（`scripts/github_push.py`） | 输出 commit 短哈希与提交链接 |
| 5 | Cloudflare Pages 建项目 + 写 Secrets + 自动部署（`scripts/cf_setup.py`） | Actions 结论 success，线上可访问 |
| 6 | （可选）同步 WorkBuddy 托管副本 | 托管链接可访问 |
| 7 | 后续修改的固定同步流程 | GitHub / Cloudflare / 线上三方一致 |

## 阶段 0：需求确认（动手前一次问清，别分太多轮）

1. **网站是什么、给谁看、要达成什么**（一句话目标）；想要的站点类型（可参考上表给建议）。
2. **页面清单与每页板块**：单页还是多页、每页放哪些内容块。
3. **内容来源**：用户提供的文件/图片/旧链接，还是让 AI 按需求起草。AI 起草时，真实事实类内容（电话、地址、价格、日期、客户名、数据）标注 `〔待确认〕`，不编造。
4. **风格方向**：默认「编辑感 · 极简现代」（暖纸底 + 墨色 + 一个重音色），或用户指定的参考站/品牌色/深色或浅色。可提供 2–3 个风格关键词让用户选。
5. **语言**：默认简体中文（`lang="zh-CN"`），可双语。
6. **GitHub 仓库名**：必须询问，确认归属账号（个人 / 组织）与私有或公开（默认私有）。
7. **Cloudflare Pages 项目名**：必须询问，小写字母/数字/连字符，决定 `<name>.pages.dev`；可给建议名让用户确认。
8. **是否要 WorkBuddy 托管副本**（若当前环境有站点托管能力）；**自定义域由用户自己绑**，不代做，只在最后告知入口。
9. **凭证**（到阶段 4/5 再要也行）：GitHub token（`repo` + `workflow`）、Cloudflare API token（Account → Cloudflare Pages → Edit）、Account ID。
   - 凭证只走环境变量 `GITHUB_TOKEN` / `CLOUDFLARE_API_TOKEN` / `CLOUDFLARE_ACCOUNT_ID`；**绝不写入任何文件、README、提交内容、日志或回复**。
   - 用户若在聊天里粘过 token，收尾时提醒其撤销旧 token。

开工前给 3–5 行短方案（站点类型 + 页面结构 + 风格关键词 + 上线流程），用户点头后动手；大改版同样先出短方案。

## 阶段 1：从零搭建

在**全新的空目录**里开工（命名 `<项目名>-site`，不要放 `.genie`、`.workbuddy`、`.shots` 等杂物）。先读 `references/design-and-responsive.md`，按里面的骨架、令牌、响应式硬规则、动效规范实现：

- 标准文件：`index.html`、按需的其它页面（`works.html` / `about.html` / …）、`css/style.css`、`js/main.js`、`assets/`、`.gitignore`。
- 先定信息架构与文案层级（每页 H1/H2/正文/图表数据），再写样式；HTML 用语义标签（`header/nav/main/section/article/footer`），表单控件配 `label`，图片配 `alt`。
- 视觉从令牌出发：颜色、字号 `clamp()`、间距、圆角、阴影全部走 CSS 变量；重音色可从用户品牌色或主视觉图取色，默认预设不是硬性要求。
- 导航与链接用相对路径；多页站点当前页高亮；跨页锚点写成 `index.html#about` 并配 `scroll-padding-top`。
- 动效按参考实现，避开三个坑：`prefers-reduced-motion` 不要关动画（电脑端“没动效”的根因）；加 `color-scheme: light only` 防手机自动反色；`reveal` 元素在无 JS 时保持可见。
- 不引入构建工具、外部字体或重型框架；图片先确认尺寸并压缩后放 `assets/`；不把用户素材外链到第三方图床。

## 阶段 2：对照修改

每改一处立即自检，不要攒：

```bash
node <技能目录>/scripts/responsive_check.js "<站点目录>" --shots "<工作目录>/.shots"
```

- 用图像查看工具逐张看 `.shots/index-390.jpg`、`index-768.jpg`、`index-1440.jpg` 及新增页面截图（脚本已自动滚动到底再截，揭示动画已展开），检查留白、断行、重叠、图表可读性、页脚大字裁切。
- 只改用户点名的部分；没被点名的页面/文案不要“顺手优化”。
- 结构性大改先出短方案等用户确认。
- 同一处修改连错 2 次就停下来问用户，不硬试。
- 修改前先读对应文件的当前片段，不凭记忆改。

## 阶段 3：发布前终检

- `node <技能目录>/scripts/responsive_check.js "<站点目录>"` → 四档视口（1440×900 / 1024×768 / 768×1024 / 390×844）全部 PASS（无横向溢出、无坏图、无 JS 异常）。
- 用户要求删除的内容：`grep` 关键词确认 HTML/CSS/JS 零残留。
- 站内链接与 `href`/`src` 全部指向存在的文件；导航项与实际页面一一对应。
- 全站 `grep "〔待确认〕"`，把剩余占位符列表交给用户；电话/微信/邮箱/地址等与用户确认的一致。
- 每页 `<title>`、`description`、favicon、`lang` 已填；`.gitignore` 覆盖 `.DS_Store`、`Thumbs.db`、`.shots/`、`dist/`、`node_modules/`。

## 阶段 4：推送到 GitHub

1. 复制工作流模板并替换项目名占位符：
   ```bash
   mkdir -p "<站点目录>/.github/workflows"
   sed "s/__PROJECT_NAME__/<project>/g" <技能目录>/assets/deploy-pages.yml > "<站点目录>/.github/workflows/deploy-pages.yml"
   ```
2. 先 dry-run 看文件清单（确认没有 `.shots`、`.workbuddy`、`*.genie` 等杂物混入）：
   ```bash
   python <技能目录>/scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --dry-run
   ```
3. 正式推送（仓库不存在会自动新建，默认私有；`--public` 改公开）：
   ```bash
   GITHUB_TOKEN=... python <技能目录>/scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --branch main --message "Initial site"
   ```
4. 记下输出的 commit 短哈希与提交链接。细节与报错处理见 `references/github-api.md`（`.github/workflows/` 必须推上去，否则 Actions 不会触发；token 无 `workflow` scope 会 403）。

## 阶段 5：Cloudflare Pages 新建项目并自动部署

```bash
export CLOUDFLARE_ACCOUNT_ID=...
export CLOUDFLARE_API_TOKEN=...
python <技能目录>/scripts/cf_setup.py --project <project> --repo <owner>/<name> --dispatch --wait
```

脚本做四件事：建 Pages 项目（已存在则复用）→ 用仓库公钥加密写入 `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ACCOUNT_ID` 两个 Actions Secret → 触发 `deploy-pages.yml` → 等待**当前头提交**的运行结束并输出结果与 `https://<project>.pages.dev`。失败时列出失败作业与步骤名。

验收（必做，详见 `references/cloudflare-pages.md`）：

- `curl -sS -o /dev/null -w "%{http_code}" "https://<project>.pages.dev/?v=$(date +%s)"` 返回 200。
- 抓取页面确认 `<title>` 与最新改动内容已出现（带时间戳参数绕缓存）；多页站点逐页测 200。
- 用户若已绑自定义域，根域与 `www` 各测一次；只绑了 `www` 时根域打不开属正常，明确告知用户。
- 用户要自己绑自定义域：告知入口 Cloudflare 控制台 → Workers & Pages → 项目 → Custom domains，根域与 `www` 分别添加。

## 阶段 6：可选 WorkBuddy 托管副本

若用户要托管副本且当前环境具备站点发布能力：发布/同步该站点目录，并把**完整**分享链接（含 `?sharecode=` 等全部参数）原样给用户，不截断域名或参数；旧副本失效时明确告知停用旧链接，只发新链接。

## 阶段 7：后续修改的同步流程（固定五步）

1. 改本地站点目录（仓库目录与托管副本目录保持一致）。
2. `node <技能目录>/scripts/responsive_check.js "<站点目录>"` → 全 PASS。
3. `GITHUB_TOKEN=... python <技能目录>/scripts/github_push.py --dir "<站点目录>" --repo <owner>/<name> --message "<改了什么>"`（push 即触发 Actions 自动部署）。
4. `python <技能目录>/scripts/cf_setup.py --project <project> --repo <owner>/<name> --wait`（不加 `--dispatch`，只等本次提交的运行；失败会列出失败步骤；`--inspect` 只查状态）。
5. 线上复查（带 `?v=时间戳`）→ 同步托管副本 → 向用户汇报：改了什么、commit 短哈希、Actions 结论、各访问链接。

若只是重跑部署（没改内容）：`cf_setup.py --project <project> --repo <owner>/<name> --dispatch --wait`。

## 安全红线

- 不把任何 token、Account ID 明文写进文件/提交/技能说明；临时导出用环境变量，用完 `unset`。
- 不代用户绑定自定义域、不改用户 DNS、不删用户已有仓库或项目。
- 推送脚本默认 `--private` 新建仓库；改为公开需用户明确同意。
- 只操作本任务的站点目录，不碰个人目录里的其他文件。

## 速查

| 脚本 / 文件 | 用途 |
|---|---|
| `scripts/responsive_check.js <dir> [--shots dir] [--pages a,b] [--viewports WxH,...] [--json]` | 多视口溢出/坏图/JS 错误自检 + 全页截图（Node ≥22 + 本机 Edge/Chrome，零依赖）；默认检查目录下全部 `.html` |
| `scripts/github_push.py --dir <dir> --repo <o/r> [--branch main] [--message] [--public] [--dry-run] [--no-delete]` | REST API 镜像推送，含删文件与新建仓库 |
| `scripts/cf_setup.py --project <p> --repo <o/r> [--dispatch] [--wait] [--inspect] [--skip-secrets]` | 建 Pages 项目 + 写 Secrets + 触发/等待部署 |
| `assets/deploy-pages.yml` | GitHub Actions 模板，`__PROJECT_NAME__` 替换后放到 `.github/workflows/` |
| `references/design-and-responsive.md` | 设计令牌与风格预设、版式与断点规则、动效坑、验收闭环 |
| `references/github-api.md` | 推送步骤、token 权限、报错对照表、排查命令 |
| `references/cloudflare-pages.md` | 令牌权限、首次上线命令、验收、自定义域、常见问题、回滚 |
