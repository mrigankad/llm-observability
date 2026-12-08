# Dashboards, alerts and review sampling

A dashboard shows the state. An alert says someone must act now. Build the dashboard first, then add alerts only for the numbers that have a clear action attached.

## 1. The dashboard, one screen

| Panel | Measure | Window | Note |
|---|---|---|---|
| Requests | count per route and prompt version | 1 h, 24 h, 7 d | Volume changes explain most other changes |
| Error rate | `status = error` over requests | 1 h and 24 h | Split by `error_type` |
| Latency | p50 and p95 of `latency_ms` | 1 h and 24 h | Add time to first token if the UI streams |
| Cost | sum of `cost_usd` per day, and per 1k requests | 7 d | Daily bars, with the 7-day median as a line |
| Tokens | `tokens_in` and `tokens_out` per request, median and p95 | 24 h | Input growth is the usual cost driver |
| Refusals | share of records with `refused = true` | 24 h | Split by route |
| Tool calls | calls per request, failure rate per tool | 24 h | A tool that fails often drives latency and errors |
| Feedback | up and down counts per prompt version | 7 d | Needs at least 30 votes to mean anything |
| Prompt versions | requests and error rate per `prompt_version` | 7 d | The before and after view for every prompt change |

Rules for the layout:
- Put the four alert numbers (error rate, p95, cost, refusal rate) in the top row, with their thresholds drawn on the chart.
- Show percentiles, not averages. An average latency of 900 ms can hide a p95 of 6,000 ms.
- Every chart has a unit in its title: ms, USD, %, tokens per request.

## 2. Alert rules

Use windows long enough to ignore single bad requests, and short enough to act on. Each rule names an owner role, not a person.

| Alert | Condition | Window | Severity | Owner role | First action |
|---|---|---|---|---|---|
| Error rate high | error rate above 2 percent | 15 min | page | on-call engineer | Check `error_type`. A spike in `rate_limit` means a quota or retry storm. |
| Latency p95 high | p95 above 3,000 ms | 10 min | page for user-facing routes, ticket otherwise | on-call engineer | Check provider status, then tool latency spans |
| Cost spike | daily cost above 2 times the median of the previous 7 days | end of day, or hourly run-rate above 2 times | ticket, page if above 5 times | product or platform lead | Check request volume, then tokens per request, then a new route |
| Refusal rate high | refusals above 5 percent of requests | 1 h, and 2 times the 7-day baseline | ticket | product owner | Read 20 refused samples; check whether a prompt or a policy change caused it |
| Empty output | more than 1 percent of outputs empty | 15 min | page | on-call engineer | Check the stop reason and the output cap |
| Prompt regression | error rate or feedback down by 10 points for one `prompt_version` against the previous version | 24 h after a release | ticket | prompt owner | Roll back the prompt version or hold the rollout |

Thresholds are starting points. Set them from the first two weeks of baseline data: the alert fires on a clear departure from normal, and the baseline is written next to the rule.

## 3. Alert hygiene

- Every alert has a one-line runbook: what it means, what to check first, and who decides on rollback.
- Count how often each alert fires each week. An alert that fires with no action for two weeks in a row gets its threshold changed or is removed.
- Silence alerts for planned changes only, with an end time and a reason written in the silence.
- Test each alert once with a synthetic bad record in staging, so the path from the metric to the pager is proven.

## 4. Review sampling

Automated numbers miss bad answers that look fine to a classifier. Sample outputs for a human to read.

| Item | Rule |
|---|---|
| Sample size | 50 traces per prompt version per week, drawn at random, and 20 extra from refused or low-feedback traces |
| Who reviews | A reviewer who is not the prompt author. Two reviewers on a random 10 percent to measure agreement. |
| Rubric | Three questions per trace: is the answer correct for the input, does it follow the format, does it avoid anything it should not say. Score each 0 or 1. |
| Output of the review | A table of scores per prompt version, the failing traces with their trace ids, and one line per failure pattern |
| Cadence | Weekly for the first month after a release, then monthly |
| Storage | Reviewed samples are stored with redaction applied. Raw text is kept only when the policy allows it. |

Feed the review into the eval set. A failing trace that a human confirmed becomes a new item in the eval set, with its expected output.

## 5. Feedback

- Capture thumbs up and down with the trace id attached, at the point the user sees the answer.
- Read the free-text reason if one is given, but redact it first.
- Do not treat a thumbs-down as a label on its own. Users vote down for many reasons. Use it to pick traces for review.
- Track the share of responses with feedback. A 1 percent feedback rate is not a quality signal.

## 6. Checklist before a dashboard goes live

- [ ] Every panel has a window and a unit.
- [ ] Percentiles are used for latency.
- [ ] Each alert has a threshold, a window, a severity, an owner role and a runbook line.
- [ ] Baseline numbers for the thresholds are written next to the rules.
- [ ] `check_traces.py` runs on a day of real logs and scores at least 90.
- [ ] A review sample has been drawn and scored once.
