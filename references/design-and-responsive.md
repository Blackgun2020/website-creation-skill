# 设计规范 · 响应式 · 动效 · 验收（任意网站通用）

本文件是默认实现参考，不是限制：用户给了品牌色、参考站或明确风格时，以用户为准，只保留这里的**响应式硬规则、动效避坑、验收闭环**。

## 1. 站点骨架（纯静态、零构建、零外部依赖）

```
<站点目录>/
├─ index.html              首页/主页面
├─ <page>.html             其它页面（按需：works / about / services / article …）
├─ css/style.css           唯一样式表（多页共用）
├─ js/main.js              IIFE，无模块打包，所有页面共用
├─ assets/                 图片、图标；照片长边压到 ≤1600px
├─ .gitignore              .DS_Store / Thumbs.db / .shots/ / dist/ / node_modules/
└─ .github/workflows/deploy-pages.yml
```

- 全部用相对路径（`css/style.css`、`works.html`、`index.html#about`），保证 Pages 默认域、自定义域、本地预览一致。
- 不引外部字体与 CDN JS（可选的匿名统计脚本除外）；字体用系统栈。
- 每页 `<head>` 至少包含：`charset`、`viewport`、`title`、`description`、`theme-color`、`color-scheme=light only`、`supported-color-schemes=light`、`rel="icon"`（内联 SVG data URI 即可）；`<html lang="zh-CN">`。
- 多页共用同一份 CSS/JS；header/footer 每页手写一致，当前页导航加 `.is-active`。

## 2. 默认风格预设：「编辑感 · 极简现代」

适用于个人主页、作品集、工作室/企业站、落地页。特征：暖纸底 + 墨色正文 + **一个**高纯度重音色；等宽大写小标签与编号（`01 / 02 / 03`）做层级；细线分隔；超大 `clamp()` 标题；页脚超大描边字（`-webkit-text-stroke`）压边；滚动字带；细网格与颗粒质感（`body::after` 固定层 `opacity:.05`、`pointer-events:none`）。每屏只允许一个重音焦点。

```css
:root {
  color-scheme: light only;

  --ink: #0f1115; --ink-2: #2b2e36; --ink-3: #4b4f5a; --muted: #6d717c;
  --paper: #f3f3ef; --paper-2: #eceae3; --surface: #fff;
  --line: rgba(15,17,21,.12); --line-soft: rgba(15,17,21,.07);
  --accent: #4a5bd0; --accent-deep: #3443a8; --accent-soft: #e9ecfa;   /* 换成品牌色或主视觉取色 */

  --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC",
    "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans SC", "Helvetica Neue", Arial, sans-serif;
  --font-mono: ui-monospace, "SF Mono", "Cascadia Mono", "JetBrains Mono", Consolas, monospace;

  --fs-hero: clamp(3.2rem, 8.4vw, 6.6rem);
  --fs-h2: clamp(2rem, 4.2vw, 3.35rem);
  --fs-h3: clamp(1.1rem, 1.8vw, 1.35rem);
  --fs-sm: .9rem; --fs-xs: .76rem;

  --container: 1240px;
  --gutter: clamp(1.25rem, 4vw, 2.75rem);
  --section-y: clamp(4.5rem, 8vw, 7rem);
  --radius: 18px; --radius-lg: 28px;
  --shadow-sm: 0 1px 2px rgba(15,17,21,.04), 0 6px 18px -8px rgba(15,17,21,.1);
  --shadow-md: 0 18px 44px -22px rgba(24,32,74,.28);
  --shadow-lg: 0 44px 90px -44px rgba(24,32,74,.42);
  --ease: cubic-bezier(.22,.61,.36,1);
  --ease-out: cubic-bezier(.16,1,.3,1);
  --header-h: 76px;
}
```

其它风格方向（用户指定时替换令牌即可，版式与响应式规则不变）：
- **科技 / SaaS**：近黑底 `#0b0d12` + 冷白文字 + 电光蓝/青重音，卡片玻璃感，强调数据与界面截图。
- **生活方式 / 消费品牌**：米白或奶油底 + 森林绿/赤陶重音，大图 + 衬线标题，圆角更大。
- **极简黑白**：纯白底 + 近黑字 + 单一荧光重音，无阴影，粗细对比排版。
- **期刊 / 文档**：暖白底 + 黑字 + 衬线正文，窄栏 `max-width: 68ch`，目录吸顶。

## 3. 响应式硬规则（三端必须通过）

- 全局：`*,*::before,*::after{box-sizing:border-box}`；`img{max-width:100%;height:auto;display:block}`；`body{overflow-x:clip}`；grid/flex 子项加 `min-width:0`；长电话/邮箱/URL 加 `overflow-wrap:anywhere`。
- 断点：`≥1180px` 完整桌面（可加右侧分区圆点等装饰性浮层）；`900–1179px` 收紧列宽与间距；`≤900px` 折叠导航为菜单按钮、多列改单列/双列、隐藏装饰浮层；`≤600px` 主按钮全宽、标题降一档、`--section-y` 收到 `clamp(3.5rem, 12vw, 4.5rem)`。
- 首屏高度用 `100svh`/`100dvh` 而非 `100vh`（手机地址栏会吃掉高度）。锚点滚动留出导航高度：`html{scroll-padding-top:calc(var(--header-h) + 20px)}`。
- 触屏：`@media (hover:none)` 给按钮/卡片 `:active` 反馈（缩放 0.97 / 底色变化）；任何信息不能只在 `:hover` 时出现。可点区域 ≥ 44px 高（脚本在 ≤600px 视口会给“触控目标偏小”提示，不强制失败）。
- 表格、宽图表、甘特图、代码块外层套 `.scroll-x{overflow-x:auto;-webkit-overflow-scrolling:touch}`；行内标签列固定宽度、`white-space:nowrap`，不要靠缩字号硬塞。
- 导航：`≤900px` 折叠为菜单按钮（≥44×44），展开时 `aria-expanded` 同步；下滑隐藏、上滑出现的 header 用 `transform: translateY(...)`，不要改 `top`。
- 表单：单列、输入框 `font-size:16px` 起（iOS 聚焦不放大）、`label` 可见。
- 必须脚本实测，不凭感觉：1440×900 / 1024×768 / 768×1024 / 390×844 四档全部无横向溢出。

## 4. 动效规范（含踩过的坑）

**坑 1：电脑端“没有动效”**。根因是系统开启“减少动态效果”时，`@media (prefers-reduced-motion: reduce)` 把动画时长全归零。正确做法：
- 不写全局 `prefers-reduced-motion` 关闭规则；默认开启动效。
- 页脚放一个“动效”开关按钮，切换 `<html class="no-motion">`，状态存 `localStorage`（如 `site-motion`），CSS 只对 `.no-motion` 关闭动画/过渡并把 `.reveal` 直接设为可见。
- 加载时先读 `localStorage` 并同步按钮文案。

**坑 2：手机浏览器整站反色**。根因是浏览器自动深色。修复：HTML 两个 meta + CSS `color-scheme: light only`（见第 2 节）。

**坑 3：`reveal` 元素初始不可见**，无 JS 或全页截图时出现大片空白。方案：JS 先给 `<html>` 加 `.js` 类，CSS 只在 `.js` 下隐藏待揭示元素；`IntersectionObserver` 加 `.is-visible` 后 `unobserve`；未加 `.js` 时元素默认可见。

动效清单（均已验证，可整套复用）：
- 揭示：`.js .reveal{opacity:0;translate:0 24px;transition:opacity .8s var(--ease-out), translate .8s var(--ease-out)}`，`.reveal.is-visible{opacity:1;translate:0}`；`[data-stagger] > *` 用 `transition-delay: calc(var(--i,0) * 70ms)`（JS 给子项写 `--i`）。
- 顶部滚动进度条：`position:fixed;top:0;left:0;height:3px;background:var(--accent);transform-origin:0 50%;transform:scaleX(var(--p))`。
- 首屏大标题逐字入场：每个字包 `<span class="ch"><i>字</i></span>`，`i` 做 `translateY(110%) → 0` 交错延迟。
- 旋转徽章：绝对定位 SVG 圆环文字 `animation: spin 18s linear infinite`。
- 图表：环形 `stroke-dasharray: var(--circ); stroke-dashoffset: calc(var(--circ) * (1 - var(--p)))`；条形 `.bar-fill{width:0}`，`.is-visible .bar-fill{width:var(--w)}`；数字计数用 `requestAnimationFrame` 缓动 ~1.2s（按需用于统计卡）。
- 光标跟随点：仅 `@media (hover:hover) and (pointer:fine)` 启用，`mix-blend-mode:difference`，悬停交互元素时放大为细环；触屏不渲染。
- 磁吸按钮 `[data-magnetic]` 与光斑 `.spot`（写 CSS 变量 `--mx/--my`）：`pointermove` 里用 rAF 批处理，`pointerleave` 复位。
- 页面幕布 `.page-veil`：加载后向上收起。
- 大按钮 `.btn--xl`：桌面 `min-height:60px;padding:1.05rem 2.2rem`，`≤600px` 宽度 100%；落地页首屏与页尾各放一个主 CTA，文案一致。
- 动效只做“入场 + 悬停 + 滚动进度”三类，不堆砌；每个动效都要在 `.no-motion` 下优雅退化为静态。

## 5. 对照修改 → 验收闭环

```bash
node scripts/responsive_check.js "<站点目录>" --shots "<工作目录>/.shots"     # 全部页面 × 四档视口 + 全页截图
node scripts/responsive_check.js "<站点目录>" --pages index.html --viewports 390x844,1440x900   # 局部复查
```

1. 脚本全部 `PASS`（无横向溢出、无坏图、无 JS 异常）。有 `FAIL` 先看 `越界元素` 定位到具体选择器再改 CSS。
2. 用图像查看工具打开 `.shots/<页面>-390.jpg`、`-768.jpg`、`-1440.jpg`（脚本先自动滚到底再截图，滚动揭示内容已展开）逐张检查：留白是否匀称、标题断行是否合理、卡片是否重叠、图表数字是否完整、页脚描边字有没有被裁切。
3. 改完一处只重跑受影响的页面与视口；提交前跑一次全量。
4. `.shots` 不进仓库（`.gitignore` 已含）。
5. 只改用户点名的部分，不顺手改文案/结构；结构性大改先给短方案等确认。

## 6. 内容约定

- 真实事实类内容（电话、微信、邮箱、地址、价格、日期、客户名、统计数字）只来自用户提供的资料；没有就写 `〔待确认〕` 并在交付时列出。纯宣传性文案（标语、卖点描述）可起草，但不得虚构可被验证的事实。
- 用户提供的资料里有图片/二维码无法提取时，只用已确认的文字信息展示，并告知用户缺了什么。
- 用户要求删除的板块要删干净：HTML 结构、导航入口、其它页面引用、CSS 选择器、JS 逻辑一起清；改完 `grep` 关键词确认零残留。
- 对外展示联系方式/地址前确认用户同意公开（用户提供的通常视为同意，但要在交付说明里列出已公开的信息项）。
