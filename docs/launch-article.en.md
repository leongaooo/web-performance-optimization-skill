# Your agent should measure the wait before it optimizes anything

> Draft for DEV.to. Companion piece in Chinese: [launch-article.md](launch-article.md).
> Rule for this piece: only numbers I actually produced this week; everything unverified is labelled unverified.

## The usual wrong prescription

Ask an AI coding agent why a page takes five seconds to become usable and you will usually get a list of remedies: preload the hero image, convert to WebP, split the route bundle, memoize the component. None of these are wrong. They answer a different question — "what else can be shrunk" — instead of "what is the user actually waiting for".

Three mismatches show up again and again:

1. **The wait is in the wrong place.** The first business request leaves at 800ms, and the user still sits there for 8 seconds — because the chain contains a cancel and a 503 retry.
2. **The finish line is wrong.** HTTP 200 gets declared "done", while the list is still a skeleton; the payload arrived, the state check did not.
3. **The conditions are wrong.** 1.2s faster on the dev server, zero difference in the production build, and the optimization gets blamed.

I packaged the judgement I use into an agent skill called `web-performance-optimization`. Its point is not to save you a tool install; it is to make the agent nail those three things down before it touches code.

## Three hard constraints

**One: rewrite "slow" as an observable start/end event.** Not "first paint", not "page load". "Navigation → login field editable." "Click filter → correct rows painted." Time the first business request, the first valid state and the key control separately. HTTP 200, page mount, network idle — none of them, alone, proves usability.

**Two: one factor per experiment, with a written disproof condition.** Every experiment records evidence → change point → which metric should move → what result would prove me wrong. Estimated savings from tooling are hints: never summed, never reported as measured. Grouped changes can only be attributed to the group, so it would rather spend one more round than ship a "40% faster after optimization" claim.

**Three: re-measure under identical conditions.** Dev server, production build preview, real deployment — kept apart. Warm and cold cache apart. Simulated and real backend apart. Different conditions, no speedup claim. This is the rule people dislike most and the one that saves the most arguing: "the optimization failed" turns into "the conditions were wrong, measure again".

## One real reading: 800ms versus 7.6 seconds

The skill ships a small offline tool that answers exactly one question: from document navigation to the first business request leaving, how many milliseconds, and how many attempts did that chain burn.

Against the minimal public HAR in the repo:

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

`document_to_marker_ms: 800` says the request was not late — resource discovery is not the problem. `attempts: 3`, `cancelled: 1`, `failed: 1` is the actual finding: cancelled once, hit a 503, succeeded on the third try. The user's 7.6 seconds burned inside the retry chain.

So the next step is not preload. It is: who cancelled that request, and was the 503 a rate limit or a timeout? Same HAR, two readings, two completely different changes.

Two conservative rules in the tool are deliberate:

- Only transfer sizes recorded by the exporter are summed. Missing ones are reported as `partial_transfer_bytes`; decompressed sizes are never used to plug the gap and make a nicer number.
- Fixed output fields only: **no URLs, no file names, no HAR content echoed**. Parse failures do not print the original exception either. Text read from a HAR is treated as data, never as instructions.

## I ran a comparison, and it is weak evidence

New version versus previous version, three synthetic tasks (business wait, local render, field data and CI budgets), one answer each, graded by hand against decision points:

| Version | Passed / total | Pass rate |
| --- | --- | --- |
| New | 10 / 10 | 100% |
| Previous | 9 / 10 | 91.7% |

The one missing point is specific: what happens after a performance budget is exceeded. The previous version suggested "temporarily keep 2.5s" without explaining where that number comes from or what to do when it trips. The new version separates the field p75 "good" threshold from a CI budget and spells out alert → re-measure → agree a threshold.

**And the limits, stated plainly**: three synthetic tasks, one run each, model-graded, no real browser, no field data, no release pipeline. It shows the checklist covers these decision points. It does not show that installing this makes a page two seconds faster.

I would rather keep that line than swap it for a prettier percentage.

## Install

```sh
git clone https://github.com/leongaooo/web-performance-optimization-skill.git ~/.claude/skills/web-performance-optimization
```

For Codex and generic agents use `~/.agents/skills/`; Cursor uses `~/.cursor/skills/`. The directory name must stay `web-performance-optimization`. Python 3.9+, standard library only, no network. The skill content is in Chinese; English prompts work, the output follows the Chinese wording.

## What is missing

A real before/after on a real site: same machine, same network, same build, one "define the finish line → single-factor change → re-measure" cycle, with the HAR and both timings published.

If you have a page that is slow for no clear reason — especially the "API is fast, users still wait" kind — send a sanitized HAR and I will run the workflow and publish the numbers, including the case where it proves me wrong.

Repo: https://github.com/leongaooo/web-performance-optimization-skill
