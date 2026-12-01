# Track 02 六张证据图

日本冻结快照在 `data/static/jp_baseline/`。中国增量和低频原值在 `data/demo/cn-japanification/`。长表每行记录观测期、单位、来源和版本。已核实的发布日单列。原表未逐期提供发布日时，使用版本日期控制快照可得性。来源、系列键及使用条款见 [sources.yaml](sources.yaml)。

## 前端数据

六个文件位于 `data/demo/cn-japanification/charts/`。每个文件含 `schema_version` 和 `as_of`。

| 文件 | 读取方式 |
| --- | --- |
| `01-credit.json` | 每国一个分面，分别按本币万亿和债务占 GDP 百分比切换。`archived_comparison` 固定保存两国原始比较窗及 BIS 版本。 |
| `02-housing.json` | `peak_adjusted` 含真实季度、原指数、距峰季度和峰值选窗。中国副图的投资和土地出让收入采用累计同比。商品房销售面积为可选背景。 |
| `03-prices.json` | GDP 平减指数、核心 CPI、生产价格分别绘制。Track 01 中国点含现有观测或派生引用。日本 CPI 排除生鲜食品，中国核心 CPI 排除食品和能源。日本 1995Q1 切换 GDP 平减指数基准。 |
| `04-households.json` | 中国按 Q1 至 Q4 分组比较同季累计平均消费倾向。年度调查含自产自用项目。日本历年名义消费、净储蓄、储蓄率按 1994 年 SNA 口径分段，金额与比率使用独立轴。 |
| `05-employment.json` | 日本在 2012 年切分旧Ⅰ/Ⅱ类和新制。新制为综合职（含院卒、大卒）与大卒一般职。分母为同年本科毕业总数，报考为人次。中国旧口径绘 2023 年 1–6 月散点，新口径从 2023 年 12 月起。中国国考审查、实考、计划数和高校毕业生预估单列。 |
| `06-bop.json` | 中国 CNY 和日本 JPY 分别用万亿本币与独立轴。`featured` 为指定的中国前三季和日本历年初值。日本 2025 修订值也在年度分面。1985–1987 年货物、服务仅提供合计。1988–1995 年使用 BPM5 补充分项，历史原表间最大残差 5 亿日元。1996 年起为 BPM6 或按 BPM6 重述。 |

## 本地回放

在仓库根目录用项目的 Python 3.14 运行。BIS 文件接受官方平铺 CSV、宽表 CSV 或各自的 ZIP。日本冻结基线首次导入可加 `--country JP`。后续日本基线修订需审阅版本再写入。

```powershell
python scripts/fetch_track02_bis.py --credit WS_TC_csv_col.zip --housing WS_SPP_csv_flat.zip --credit-vintage 2026-09-14 --housing-vintage 2026-11-26
python scripts/fetch_track02_nbs.py households --csv household-export.csv --vintage 2026-12-01
python scripts/fetch_track02_nbs.py employment --csv unemployment-export.csv --vintage 2026-12-01
python scripts/build_track02_data.py --as-of 2026-12-01
python scripts/verify_track02_data.py --as-of 2026-12-01 --require-returns
```

NBS 支持首列为 `指标`、各列为年月或季度的导出，以及首列为 `period`、各列为指标名或 `series_id` 的转置 CSV。新口径数据按月提供完整三组。收支按季提供同批次全国人均名义累计收入和支出。固定发布表可用 `--release-date` 和 `--source-url`，历史库导出用抓取日作 `--vintage`。GBK 文件可指定 `--encoding gb18030`。两个回放入口在校验后原子写入，同一输入可重复运行，历史版本保留。

日经和 MSCI 原始表及复算输入留在仓库忽略的本地资料区。其他工作站可用 `--returns-input` 指向本地 JSON。需要 `nikkei_price_jpy`、`nikkei_total_return_jpy` 和 `msci_annual_net_returns_usd`。日经字段按年份索引年末点，MSCI 字段按年份索引高股息和母指数的净回报百分比对。公开构建的六张图使用公开快照。
