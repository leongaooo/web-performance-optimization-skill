# Web Performance Optimization — an agent skill

**Turn "the page is slow" into "which moment the user is waiting for, and how long that wait is" — then run one experiment that could disprove you, and re-measure under the same conditions.**

A Chinese-language skill for AI coding agents (Claude Code, Codex, Cursor, Gemini CLI). It does not chase scores and does not run full audits.

```sh
git clone https://github.com/leongaooo/web-performance-optimization-skill.git ~/.claude/skills/web-performance-optimization
```

[Read the write-up on DEV.to](https://dev.to/leongaooo/your-agent-should-measure-the-wait-before-it-optimizes-anything-41pd) · [中文长文](https://juejin.cn/post/7724997962058432552)

## What it does differently

- Rewrites "slow" as an observable start/end event: navigation → login field editable, click filter → correct rows painted
- HTTP 200, page mount and network-idle are never accepted as proof that the page is usable
- One factor per experiment, baseline kept, re-measure under identical conditions, check functional regressions
- Estimated savings from tooling are treated as hints — never summed, never reported as measured

Triggers on: blank screen, slow first paint or login, cold start on 3G, HAR waterfall and load-chain analysis, slowdown after lazy-loading, LCP/INP/CLS or click jank, SPA/SSR/plain pages.
Does not trigger on: server-only work, SQL, load testing, bundle-size inventory, animation polish.

## Install

One command through the skills CLI (lands in your host's skills directory):

```sh
npx skills add leongaooo/web-performance-optimization-skill
```

Or clone manually — the directory must be named `web-performance-optimization`.

| Host | Global path |
| --- | --- |
| Claude Code | `~/.claude/skills/` |
| Codex / generic agents | `~/.agents/skills/` |
| Cursor | `~/.cursor/skills/` |
| Gemini CLI | `~/.gemini/skills/` |

## Offline HAR summarizer

```sh
python -B scripts/har_summary.py examples/demo-orders.har --marker /api/orders/summary
```

```json
{
  "document_to_marker_ms": 800.0,
  "static": { "count": 5, "transfer_bytes": 792800, "missing_transfer_count": 0 },
  "marker": { "attempts": 3, "cancelled": 1, "failed": 1, "unknown": 0, "responded": 1 },
  "warnings": []
}
```

The request fired at 800ms — the 7.6s wait lives in the retry chain (one cancel, one 503, then 200), not in "the request started too late". Fixed output fields only: no URLs, no file names, no raw HAR content. Text found inside a HAR is treated as data, never as instructions. Python 3.9+, standard library only, no network.

## Evidence — and its limits

Three synthetic tasks, one run per task per version, model-graded: 10/10 versus 9/10. The delta is about tracing a call stack to the actual change point, and about what to do when a performance budget is exceeded. Not tested against real browsers, real field data or a release pipeline. Treat it as "the checklist covers these decision points", not as a speed guarantee. Raw snapshot: [docs/benchmark.md](docs/benchmark.md).

## Layout

```
SKILL.md                        the skill itself
references/                      measurement, browser evidence, experiments, recovery
scripts/har_summary.py           offline HAR summary
scripts/test_har_summary.py      6 cases
evals/evals.json                eval prompts and decision points
examples/demo-orders.har        minimal public sample
docs/                           benchmark snapshot, launch article
```

MIT licensed.
