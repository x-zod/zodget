# ZodGet · 航空货运实务参考

个人自用的国际航空货运实务参考站。基于公开站点镜像并脱敏，数据为静态快照。

**线上地址**：<https://x-zod.github.io/zodget/>
**仓库**：<https://github.com/x-zod/zodget>

## 部署

**GitHub Pages**：仓库 Settings → Pages → Source 选 `main` 分支根目录。
站点使用全相对路径，可直接部署在仓库根目录或子路径（如 `username.github.io/repo/`）下。

**本地打开**：直接双击 `index.html` 即可（`file://` 协议下功能完整）。

### 推送更新

```powershell
powershell -ExecutionPolicy Bypass -File ".\tools\push_github.ps1"
```

脚本会自动：定位 git.exe（PATH 里没有时找 WorkBuddy 自带 PortableGit）→ 清掉失效的全局代理 → 提交 → 推送到 `origin main`。

> **Windows 注意**：`.ps1` 文件必须保持纯 ASCII。Windows PowerShell 5.1 在没有 BOM 时按 GBK 读脚本，中文和 `→` 会变成乱码并直接导致语法错误。
>
> **代理注意**：全局 git 配了 `http://127.0.0.1:7890`，该端口不通时 git 连不上 GitHub（但 curl 仍正常）。脚本在仓库级把 proxy 置空来覆盖全局设置，不影响你其他项目。

## 目录结构

```
index.html          首页
routes.html         全球航线库（含我司签约链路内嵌）
bsa.html            BSA · 我司签约产品总览
daily-news.html     空运每日动态
tools.html          学习工具总台
carriers/*.html     46 家航司专馆
data/daily-news/    每日新闻月度归档 JSON
media/              图片资源
style.css           全局样式（部分页面有各自内联样式）
tools/update_data.py    数据更新脚本
tools/parse_dl_schedule.py  DL 官方时刻表 PDF 解析器
tools/push_github.ps1  PowerShell 提交推送脚本（Windows）
tools/push_github.sh   同上，Bash 版
data/dl/               DL 宽体解析结果（widebody-2027-01.json）
```

## 数据快照

| 数据 | 时点 | 规模 |
|---|---|---|
| 每日新闻 | 2026-12-31 07:52 | 活跃 360 条 · 当月归档 523 条 |
| 航线库 | 2026-12-30 冬春航季 | 46 航司 / 574 机场 / 1443 直飞 / 2568 中转辐条 |
| 我司签约产品 | AA 2026-12 / DL 2027-01 | 111 条经 HNL 链路 + 80 条经 HND 链路 |
| 货机运力动态 | 2026-W51 | — |
| DL 宽体网络 | 官方 2027-01 时刻表 PDF | 372 条班表 / 370 航班航段 / 262 对 O-D / 8,285 计划航段 / 63 航点 |

**均为静态快照，不会自动更新。** 需要更新时跑下面的更新脚本。

## 数据更新

```bash
python3 tools/update_data.py --dry-run   # 只对比，不写入
python3 tools/update_data.py --backup    # 实际更新，更新前存快照到 .backup/
```

脚本从原站拉取最新数据文件并**合并**回本地，保留本地专属内容：

| 文件 | 策略 |
|---|---|
| `daily-news-data.js` / `bot-news-data.js` / `dual-use-data.js` / `freighter-weekly-data.js` / `airports-data.js` | 整文件替换 |
| `routes-data.js` | 合并：取原站新数据，保留本地 DL 航司条目、`my_own_*` 签约集合、AA 的「我司签约」字段后缀 |
| `data/daily-news/*.json` | 按主数据里的 `archiveMonths` 清单同步月度归档 |
| `my-products-data.js` / `own-routes-data.js` / `own-routes-hnd-data.js` | 原站无同名文件，本地保留不动 |

### DL 官方时刻表更新

DL 宽体网络数据来自 deltacargo.com 官方月度时刻表 PDF（每月 15 日前后更新上月、次月版本）：

```bash
# 1) 下载官方 PDF 到本地（需浏览器 UA，站点有 Akamai 防护）
#    https://www.deltacargo.com/Cargo/catalog/network 页面取当月链接
#    文件名格式：January2027InternationalFlightSchedule.pdf / January2027DomesticFlightSchedule.pdf
# 2) 解析
python3 tools/parse_dl_schedule.py <PDF所在目录> January2027
# 3) 把结果写入 data/dl/widebody-2027-01.json，并同步 carriers/dl.html 的统计数字
```

解析口径：只取 PDF 的 `WIDEBODY` 段；每行含机型、航班号、DOW 周频次、生效起止日；
计划航段 = 周频次 × 生效周数。`NARROWBODY` 段不计入宽体统计。

更新后建议跑一次全站回归（逐页加载检查 console error 与 404）。

## 已知限制

- `track.html`（主单起飞通知）依赖原站邮件服务，已禁用，仅保留页面作参考。
- 每日新闻的「历史月归档」只包含当前月；更早月份需另行获取。
- 存档按月归档，原站每月只保留当月 + 当前；跨月后旧月 JSON 会 404（页面有降级，会从活跃数据按月过滤）。

## 说明

内容与数据版权归原作者所有。本仓库为个人学习参考，请勿再分发或用于对外商业用途。
