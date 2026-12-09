# Track 02 更新与发布手册（Update Playbook）

**专题：** 中国日本化观察 / China Japanification Monitor (`research/cases/cn-japanification/`)  
**更新节奏：** 季度监测更新 · 半年度结构判断重审  
**原则：** 离线构建、公开统计快照优先、失败保留上次有效快照；仅允许再分发来源进入公开下载。

---

## 1. 数据更新入口

所有命令在仓库根目录使用 Python 3.14 运行；相同输入重复执行结果幂等，先校验再原子替换。

| 数据层 | 更新脚本与命令 | 说明 |
| --- | --- | --- |
| **BIS 信用与房价** | `py -3.14 -X utf8 scripts/fetch_track02_bis.py --credit WS_TC_csv_col.zip --housing WS_SPP_csv_flat.zip --credit-vintage YYYY-MM-DD --housing-vintage YYYY-MM-DD` | 默认更新中国序列；日本冻结基线（`data/static/jp_baseline/`）仅在确认上游修订后加 `--country JP` 审阅更新。 |
| **NBS 住户收支** | `py -3.14 -X utf8 scripts/fetch_track02_nbs.py households --csv household-export.csv --vintage YYYY-MM-DD` | 季度全国人均名义累计收入与支出；支持 GBK 导出（`--encoding gb18030`）。 |
| **NBS 分年龄失业率** | `py -3.14 -X utf8 scripts/fetch_track02_nbs.py employment --csv unemployment-export.csv --vintage YYYY-MM-DD` | 2023-12 起不含在校生的新口径（16–24、25–29、30–59 岁），与旧口径分离存放。 |
| **Track 01 与低频快照** | 复用 `data/demo/observations/` 与 `data/demo/cn-japanification/` | 财政土地出让收入、SAFE 国际收支、国考与毕业生预估按源发布节奏审阅补录。 |

---

## 2. 离线复算与公开快照校验

先将当期 BIS CSV/ZIP 与 NBS CSV 按上表导入仓库快照，再运行以下命令。刷新可在只有公开 checkout 的环境运行，源文件缺期保持缺失。

```powershell
# 更新 10 组 V3 图表和合并包
py -3.14 -X utf8 scripts/build_track02_v3.py --refresh --as-of YYYY-MM-DD
py -3.14 -X utf8 scripts/verify_track02_data.py

# 同步旧版下载（仅用于兼容旧链接）
py -3.14 -X utf8 scripts/build_track02_data.py --as-of YYYY-MM-DD
py -3.14 -X utf8 scripts/verify_track02_data.py --legacy --as-of YYYY-MM-DD
```

- V3 增量刷新覆盖中国 BIS 实际住宅价格、企业与住户信用的 Event Time 序列，以及 NBS 全国住户消费倾向、三组新口径失业率和可配对的 6 月青年–成熟组差。中国住宅和信用指数使用当次 BIS vintage 的 2021Q3 重基；住户消费倾向每年保留最新完整的累计收支组合，标签注明所含季度。
- 历史点、无法由现有导出补齐的系列以及正文研究判断保持原口径，修订研究基线时重新审阅。合并包以 `chart_data_as_of` 记录新增图表数据的 vintage，`as_of` 为研究正文基线。无增量时重复运行不改变输出数据。
- `evidence/sources.yaml` 中标为 `link_only` 的日经、MSCI 数据仅提供官方外链。要复核本地回报锚点，可额外加 `--require-returns --returns-input <local_returns_inputs.json>`。


---

## 3. 站点构建、回归与发布入口

```powershell
# 构建静态站（输出 site/dist/{zh,en}/japanification.html 及 site/dist/data/japanification/*.json）
py -3.14 -X utf8 site/build.py

# 本地预览
py -3.14 -m http.server 8765 --bind 127.0.0.1 --directory site/dist

# 定向回归测试
py -3.14 -X utf8 -m pytest -q tests/test_site_build.py tests/test_site_pages.py tests/test_research_editions.py tests/test_i18n.py
```

- **分支与预览** 使用同仓 `codex/<topic>` 或 `claude/<topic>` 分支面向 `main` 提 PR，等待签名提交校验（`py -3.14 scripts/check_commit_verified.py <SHA>` 退出码 0）与对应 SHA 的 Vercel Preview。
- **发布边界：** 重大宏观数据 release 前 2 小时至后 6 小时不合并站点 PR（`docs/PRODUCT_STRATEGY.md` §20.8）；研究判断由 Owner 审阅确认后方可从 `draft` 转为正式发布。
