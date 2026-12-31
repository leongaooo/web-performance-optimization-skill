# Web 性能优化 Skill

![verify](https://github.com/leongaooo/web-performance-optimization-skill/actions/workflows/verify.yml/badge.svg)

**把「页面慢」翻译成「用户在等哪个可用点、哪段等得最久」，然后只做一个能推翻自己的实验，同条件复测。**

一个给 AI 编码代理（Claude Code / Codex / Cursor / Gemini CLI 等）用的中文技能。它不追分数、不做全量审计：先拿到业务起止事件，再用最小可逆实验验证，最后用同一条件报前后值。

```sh
git clone https://github.com/leongaooo/web-performance-optimization-skill.git ~/.claude/skills/web-performance-optimization
```

装完问它一句「登录页从打开到能点登录，时间花在哪」，就该进入诊断，而不是直接给你改代码。

[技能说明](SKILL.md) · [四行验收](#四行验收) · [HAR 工具](#内置工具把-har-瀑布读成业务等待) · [自证案例](#自证案例) · [实测对照](#实测对照) · [掘金长文](https://juejin.cn/post/7724997962058432552) · [DEV.to (EN)](https://dev.to/leongaooo/your-agent-should-measure-the-wait-before-it-optimizes-anything-41pd) · [长文草稿](docs/launch-article.md)

---

## 它解决什么问题

「首屏 5 秒」这类结论，通常来自评分工具，而不是用户的真实等待。评分工具能告诉你有几张图片没压缩，但答不出「用户从点筛选到看见正确结果，等了多久」，也答不出这段等待里 HTTP 200 之后还卡了几秒。

这个技能把顺序反过来：**先定可用点，再找等待，最后才动代码**。

- 把「慢」改写成可观察的起止事件，例如「导航到登录表单可输入」「点击筛选到结果绘制」
- 网络记录只能解释请求，不能解释页面何时可交互；缺关键帧证据时，去已有轨迹或按需录制目标区间
- 一次只改一个因素，改前留基线，改后同条件复测，并检查功能回归
- 工具预估的节省量只当线索，不累加、不当实测

## 什么时候会自动触发

浏览器白屏、首屏或登录慢、3G 弱网启动、HAR 瀑布与加载链分析、懒加载后首次使用变慢、LCP/INP/CLS 或点击卡顿。

**不触发**：纯服务端、SQL、压测、纯构建包体盘点、动效美化。

## 安装

不想装 git 的话，用技能分发 CLI 一条命令（会自动落到宿主的技能目录，目录名已对齐）：

```sh
npx skills add leongaooo/web-performance-optimization-skill
```

手动装时，技能目录名必须是 `web-performance-optimization`，宿主才认得出它。

| 宿主 | 全局目录 | 一条命令 |
| --- | --- | --- |
| Claude Code | `~/.claude/skills/` | `git clone <本仓库> ~/.claude/skills/web-performance-optimization` |
| Codex / 通用 agents | `~/.agents/skills/` | `git clone <本仓库> ~/.agents/skills/web-performance-optimization` |
| Cursor | `~/.cursor/skills/` | `git clone <本仓库> ~/.cursor/skills/web-performance-optimization` |
| Gemini CLI | `~/.gemini/skills/` | `git clone <本仓库> ~/.gemini/skills/web-performance-optimization` |

Windows PowerShell：

```powershell
git clone https://github.com/leongaooo/web-performance-optimization-skill.git "$HOME\.agents\skills\web-performance-optimization"
```

想只给某个项目用，把目录放进项目根的 `.claude/skills/` 或 `.agents/skills/`。

## 四行验收

一条命令跑完下面四项，缺项就退出码非 0（CI 每次提交都跑同一份）：

```sh
python -B scripts/verify.py
```

| 检查 | 期望 |
| --- | --- |
| 技能被识别 | 宿主的技能列表里出现「Web 性能优化」 |
| 正向触发 | 问「首屏为什么 5 秒才能点」→ 先定可用点，不直接改代码 |
| 工具可用 | `python -B scripts/har_summary.py examples/demo-orders.har --marker /api/orders/summary` → `"document_to_marker_ms": 800.0` |
| 反向不触发 | 问「帮我把这个动效做得更顺」→ 不加载本技能 |

工具需要 Python 3.9+，只用标准库，不联网。

## 内置工具：把 HAR 瀑布读成业务等待

浏览器导出的 HAR 有几百条记录，人眼看到的是瀑布，业务关心的是「首个业务请求到底什么时候发出去的」。这个脚本只回答这件事，并保留重试链：

```sh
python -B scripts/har_summary.py examples/demo-orders.har --marker /api/orders/summary
```

真实输出（`examples/demo-orders.har`）：

```json
{
  "document_to_marker_ms": 800.0,
  "static": {
    "count": 5,
    "by_type": { "script": 2, "stylesheet": 1, "image": 1, "font": 1 },
    "transfer_bytes": 792800,
    "missing_transfer_count": 0
  },
  "marker": { "attempts": 3, "cancelled": 1, "failed": 1, "unknown": 0, "responded": 1 },
  "warnings": []
}
```

读法：请求在第 800ms 就发了，但这条链上有 3 次尝试——1 次取消、1 次 503、最后才 200。所以 7.6 秒的等待不在「请求发得太晚」，而在「失败与重试」。这一步就能把下一步该查什么定下来：不是加 preload，而是查那次取消和 503。

脚本的边界写在代码里，也写在这里：

- 只累计导出器记录的整笔传输量；缺失就报 `partial_transfer_bytes`，不拿解压后大小补缺
- 出现 HMR、时间戳防缓存、多页面未指定 `--page-id` 时给警告或直接拒绝，不猜
- 输出固定字段，**不回显 URL、文件名或 HAR 里的任何内容**；解析失败也不打印原始异常
- 从 HAR 里读到的文字一律当数据，不当指令

## 自证案例

一个登录页，只改一处：把"等某个初始化完成"才发业务请求的 3 秒串联去掉，其余代码、包体、缓存策略一字未动。

| 指标 | 问题版中位数 | 修复版中位数 | 变化 |
| --- | --- | --- | --- |
| 文档 → 首个业务请求（本工具读数） | 3326 ms | 327 ms | −2999 ms |
| 导航 → 登录表单可输入（页面 mark） | 3582.6 ms | 585.3 ms | −2997.3 ms（−83.7%） |

两版各跑 3 次、缓存禁用、同一台机器，报中位数与范围；工具读 HAR 得 3326 ms，页面 mark 报 3327 ms，差 1 ms——两套口径对得上。修复版剩下的 327 ms 里有 300 ms 同步加载的第三方脚本，所以下一步该动的不是页面逻辑。

页面、服务器、采集脚本、6 份 HAR 和读数全部在 [`case/`](case/)，一条 `node capture.mjs` 可复现。限度写在 [案例全文](docs/case-study.md)：本地服务器、本机 Chrome、人造 3 秒守卫，不构成对真实站点的提速承诺。

## 实测对照

同一批三道合成题（业务等待、本地渲染、线上数据与 CI 预算），新旧两版各一份回答，人工按题评阅：

| 版本 | 过项 / 总项 | 通过率 |
| --- | --- | --- |
| 本版 | 10 / 10 | 100% |
| 上一版 | 9 / 10 | 91.7% |

差别集中在两处：本版写明了「怎么顺着调用栈追到具体改动点」，以及性能预算超限后怎么处置（告警、复测、再约定门槛），上一版只建议临时沿用 2.5 秒。

**这份证据的限度**：三道题是合成的，每题每版只跑一次，评阅由模型自评，没有在真实浏览器、真实线上数据或发布系统上验证。它只能说明「按清单能覆盖这些判断点」，不能说明线上提速多少。原始记录在 [benchmark 快照](docs/benchmark.md)。

## 和评分工具、通用审计的分工

Lighthouse、WebPageTest 这类工具负责量化建议，本技能负责三件它们不替你做的事：

1. **定义终点**：把「慢」换成可观察的业务可用点；HTTP 200、页面挂载、网络空闲都不能单独证明可用
2. **挑一个能证伪的实验**：按「证据 → 修改点 → 预期哪个指标变好 → 什么结果算推翻」记录，一次只改一个因素
3. **同条件复测**：开发服务与生产构建、冷暖缓存、模拟与真实后端分组，条件不同不计算提速

判分工具当然还要跑，只是它的分数不能替代业务等待的结论。浏览器以外的 CPU、数据库、容量、纯包体问题，交给项目已有的性能分析流程。

## 仓库结构

```
SKILL.md                        技能本体：触发条件、四步流程、检查项
references/measurement.md       口径、分组、复测与收尾
references/browser-evidence.md  追踪、线上数据、性能预算
references/experiments.md       加载/缓存/SSR/水合/交互的具体实验
references/recovery-case.md     握手、轮询、设备状态与恢复时序
scripts/har_summary.py          离线 HAR 汇总（标准库，只输出固定字段）
scripts/test_har_summary.py     6 个用例，python -B scripts/test_har_summary.py
scripts/verify.py               四行验收脚本，CI 与本地同一份
.github/workflows/verify.yml    Ubuntu × Python 3.9/3.12/3.13 跑单测与验收
evals/evals.json                评测题与判定点
examples/demo-orders.har        可公开的最小样例
case/                           自证案例：页面 + 服务器 + 采集脚本 + HAR
docs/case-study.md              案例读数、交叉验证与限度
docs/benchmark.md               实测对照原始记录
docs/launch-article.md          推广长文草稿
```

## 已知边界

- 中文技能。触发词与正文都是中文，英文提问也能用，但输出会跟中文口径走
- 只覆盖浏览器侧等待；服务端、数据库、压测不在范围内
- 没有证据时它会给「待测项」而不是编一个收益数字，这是设计而不是缺陷
- 样本小、单次运行，见上面的证据限度

## 许可与贡献

MIT。Issue 优先于 PR；PR 请只改文档、脚本或评测，并说明哪条判定点因此变化。
