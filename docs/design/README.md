# CC Macro 公开站开发与设计基线

**Research First, Visualization Second, Design Third.**

暂停独立的视觉设计探索。后续开发优先研究内容、数据加工与分析逻辑，再根据研究问题完善专业图表和组件。数据页的指标、前值与同比对照可作为展示参考，复用前先核对频率、单位和可比性。

全站由公共模板先加载 style.css 的布局与组件，再加载 [research-desk.css](../../site/static/research-desk.css) 的 OCMacro-inspired 语义变量、字体、分隔线与控件样式。冲突时以后者和本节为准。研究数据、计算、判断及证据独立于主题，模板保留内容与交互，视觉调整优先改共享 CSS。

## 可追溯参考

- #80 的分支为 codex/intellectual-minimalism-redesign，标签为 baseline-pr80-ac2fad5，提交为 ac2fad571a772dfc5c180823f92a6e83cb032ab6。下文保留其设计规范。
- #81 的三页评审版本为 5f137c6a113bb7ae8f5c3ab7b2acc8bc0a2f5401，后续共享样式推广沿用该 PR。

两者仅作参考，开发统一基于 main。研究内容成熟后，可按展示需求选择或组合样式。通过 git diff 比较指定的样式和模板片段，向当前版本移植所需规则，验证数据与交互。禁止整体回退代码而丢失新增研究成果。

## #80 规范存档

> **历史档案声明：** 原 **Masonry Red**（[`masonry-red/`](masonry-red/)）与早期 V2 benchmark（[`v2/`](v2/)）正式退役，不再作为当前视觉设计权威；相关目录作为历史设计演进与信息架构参考完整保留，不予删除。

---

## 1. 设计权威顺序

今后所有模板、样式、图表外框与交互改动均按以下优先级执行：

1. **本文件（`docs/design/README.md`）** 中的 CC Macro 产品专项规则与组件契约。
2. **[`RESEARCH_APP_DESIGN_GUIDE.md`](RESEARCH_APP_DESIGN_GUIDE.md)**：金融研究应用专项规范（密度、字号、表格数字对齐、图表语义色分离、无滚动隐藏动效）。
3. **[`PORTFOLIO_DESIGN_GUIDE.md`](PORTFOLIO_DESIGN_GUIDE.md)**：跨站统一母规范（暖纸画布、深海蓝品牌强调色、双语排版纪律、克制美学）。
4. **[`intellectual-minimalism/tokens.json`](intellectual-minimalism/tokens.json)** 与 **[`intellectual-minimalism/tokens.css`](intellectual-minimalism/tokens.css)**：现行 CSS Token 唯一数值来源。
5. 既有产品中仍然有效的功能、可访问性、路由与数据溯源契约（受 [`docs/PRODUCT_STRATEGY.md`](../PRODUCT_STRATEGY.md) 约束；设计规范绝不改变研究结论、指标口径或数据边界）。

---

## 2. 核心视觉基座（Shared Visual Foundation）

### 2.1 色彩与语义职责分离

- **主画布与承载面**：`--paper` `#f6f4ef`（全站暖米白主画布，低眩光、适合长文与高密度数字阅读）；`--surface` `#fdfcf9`（仅用于有明确功能边界的图表框、核心判断面板、弹窗与抽屉）；`--surface-soft` `#eeeae2`（表头、静默分组、折叠区轻底）。
- **文本与线条**：`--ink` `#1c2328`（标题、核心数值、正文强调与 `1.5px` 章节墨线）；`--muted` `#535d65`（次级说明、时间、来源与坐标轴刻度，禁止使用 `opacity` 稀释正文色）；`--line` `#dcd8ce`（`1px` Hairline Ledger 分隔线与常规外框）；`--line-strong` `#c3c9c8`；`--control-line` `#7b858a`（交互按钮与表单清晰边界）。
- **四类色彩职责严格分离**：
  1. **品牌与交互色**：`--accent` `#295d78`、`--accent-strong` `#1e4a61`、`--accent-wash` `#ecf0ef`，用于主操作按钮、当前导航指示、内联关键链接及默认主数据序列。
  2. **多序列对比色**：主序列 `--accent` `#295d78`，次序列 `--dusty` `#5b8bb2`，第三/对照序列 `--ink` `#1c2328` 或 `--muted` `#535d65`（辅以虚线区分），特定预警序列 `--signal-warn` `#8a6116`。**禁止将数值正负变化自动染色为经济好坏。**
  3. **研究证据与状态色**：`--signal-pos` `#1f5c45`（支持/通过/已验证，配 `--signal-pos-wash` `#e8f2ee`）、`--signal-neg` `#9e352b`（挑战/未通过/证伪，配 `--signal-neg-wash` `#f7e9e7`）、`--signal-warn` `#8a6116`（混合/待定/部分满足，配 `--signal-warn-wash` `#f7f0df`）、`--signal-neutral` `#535d65`（基线/未评估/诊断）。所有状态标签必须包含文字（及符号），颜色仅作辅助。
  4. **局部深色舞台**：`--panel` `#1a2a33`（配 `--panel-ink` `#eef3f2`、`--panel-accent` `#8cc4d2`）仅用于图表悬浮 Tooltip 或重点核心判断眉栏，绝不扩展为整页深色卡片墙。
- **浅色优先契约**：公开站始终默认渲染浅色暖纸主题（不随系统 `prefers-color-scheme: dark` 自动切换）；`:root[data-theme="dark"]` 保留为显式可选契约。

### 2.2 字体与双语排版

- **自托管字体（零外部网络请求）**：`site/static/fonts/` 自托管 SIL OFL-1.1 授权的 Latin WOFF2 子集：
  - Display（标题与品牌字标）：`"Bricolage Grotesque Variable"`
  - Body（正文与交互控件）：`"Manrope Variable"`
  - Mono（独立定量数值、时间戳、研究编号 `H0–H4` / `T-H1-*`、commit SHA）：`"IBM Plex Mono"`
  - 中文回退栈：`"PingFang SC", "Hiragino Sans GB", "Noto Sans SC", "Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei", sans-serif`
- **数字对齐**：所有表格数值、核心指标条、概率、涨跌变化与时间戳统一启用 `font-variant-numeric: tabular-nums`；可比数值列右对齐并明确保留单位与期次。
- **中文排版硬规则（`html[lang="zh-Hans"]` / `:lang(zh)`）**：
  - 标题与标签一律 `letter-spacing: 0`、`text-transform: none`（不套用英文负字距或强制大写，保留句中 `CPI`、`PPI`、`GDP`、`PBOC`、`AI` 原有大小写）。
  - 适度放宽行高：标题 `1.2–1.32`，正文 `1.72–1.8`，长文报告 `1.82–1.9`。

---

## 3. 布局范式：Hairline Ledger & Research First

1. **从卡片墙转向 Hairline Ledger（细线账本）**：
   - 使用 `1px solid var(--line)` 横向细线、纵向列分隔线、`1.5px solid var(--ink)` 章节顶线以及字号/字重对比建立清晰层级。
   - 普通新闻流、假设状态条、证据条目、政策记录、更新历史与栏目索引**不再默认包裹独立圆角灰卡**。
   - 仅在具有明确功能边界处使用 `--surface` 容器：交互式/多序列图表框、首页核心判断摘要框、弹窗与抽屉。
2. **克制圆角与扁平表面**：
   - `--radius-sm: 4px` 用于按钮、筛选切换项、状态角标、输入框与 Tooltip。
   - `--radius-md: 10px` 用于图表框与核心判断容器。
   - `--radius-lg: 16px` 仅用于大型弹窗（Modal）。
   - 淘汰 `32px` 大圆角与 `9999px` 消费级胶囊标签；页面默认零阴影（仅弹窗与悬浮浮层保留克制阴影）。
3. **品牌独立与归属**：
   - 顶部采用紧凑编辑式导航（高 `58–60px`），品牌字标为克制的 `CC Macro.`，不加 `byliyz /` 前缀，不使用酒红圆章。
   - 页脚保留低调归属链接 `A project by liyz.`（指向 `https://www.byliyz.com/`）。

---

## 4. 关键页面设计准则

- **首页（Overview）**：禁止使用消费级口号大 Hero，禁止新闻流反客为主，禁止同一研究结论重复出现三次。首屏直接呈现编辑式非对称研究总览（左：核心宏观研究问题、当前签署结论、论证摘要与政策定调；右：分析师主观概率、置信度、状态与证据/刷新时点），紧接对齐的关键宏观指标条（Headline Ledger Strip）、最新宏观变化与要闻紧凑账本、H0–H4 假设状态矩阵、正反关键证据对照及研究/数据入口；底层审计与预注册细节收纳于底部渐进展开区（`<details class="system reader-method">`）。
- **数据研究与物价（Data / Prices / Charts）**：参考 Our World in Data——图表标题直接表达研究对象或传导问题，副标题与底栏清晰交代单位、时间跨度、数据源、发布时间与口径限制；时间范围与视图切换统一使用 `4px` 细框分段控件；指标概览采用紧凑对齐的定量行/格。
- **宏观要闻与每日监测（News / Daily Desk）**：参考 Financial Times——以时间、主题/机构、标题、核心事实与摘要组成高信息密度 Hairline Ledger 列表；保留全部时间/主题筛选、Pagefind 搜索与官方发布日历交互。
- **研究报告与日本化专题（Memo / Research Editions / Japanification Track 02）**：采用出版物级阅读排版（英文约 `66ch`、中文约 `38–42` 字舒适行宽），配顶栏 `2px` 阅读进度细线、清晰的章节墨线编号、右侧粘性判断/目录栏，以及与正文紧邻的图表和可展开溯源注释。
- **假设、证据、政策与更新记录（Evidence / Policy / Updates / Method）**：强化可审计结构——使用行式账本、结构化表格与左侧精细时间线，清晰区分已验证事实（Fact）、事件（Event）、AI 候选/解释与分析师签署判断（Analyst Judgment）。

---

## 5. 动效与可访问性纪律

- **工具与数据页零隐藏**：数据筛选、图表范围切换、新闻过滤、日历与证据页立即响应（`120–180ms`），**严禁**滚动淡入或预置 `opacity: 0`。
- **克制悬停**：账本行与目录项悬停可使用 `--accent-wash` 轻底或左侧 `2px` `--accent` 细标尺，禁止卡片上浮、3D 倾斜、玻璃拟态或无限循环动画。
- **吸顶头部红线**：`<header class="top">` 保持不透明 `--paper` 背景，禁止添加 `backdrop-filter` 或 `transform`。
- **无障碍与减动效**：所有可聚焦控件统一 `2px solid var(--accent)` 清晰焦点环（`outline-offset: 2px`）；完整支持 `prefers-reduced-motion: reduce`。
