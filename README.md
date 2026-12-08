<p align="center"><img src="assets/logo.png" width="88" alt="llm-observability logo"></p>
<h1 align="center">llm-observability</h1>
<p align="center">Sets up tracing for LLM apps: prompt version, tokens, latency, cost and feedback on every request, with alerts and PII checks.</p>
<p align="center"><a href="https://github.com/mrigankad/llm-observability/releases"><img src="https://img.shields.io/github/v/release/mrigankad/llm-observability?color=111111&label=release" alt="release"></a> <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-111111" alt="MIT"></a> <img src="https://img.shields.io/badge/python-3.8%2B-111111?logo=python&logoColor=white" alt="python"> <img src="https://img.shields.io/badge/Claude%20Code-skill-111111?logo=anthropic&logoColor=white" alt="Claude Code skill"></p>
<p align="center"><img src="assets/hero.png" alt="llm-observability"></p>
## What it does
Sets up tracing and monitoring for an LLM app: a trace id per request, prompt version, model, tokens in and out, latency, cost, tool calls and user feedback. Covers sampled output review, dashboards, alerts on error rate, cost spikes, p95 latency and refusal rate, and redaction of PII before logs are written. Use when someone says "trace our LLM calls", "LLM monitoring", "observability for the model", "why did cost jump", "log prompts safely", "LLM dashboard", or "alert on model errors".

## How it works
1. **Scope gate.** Name the app in one sentence, then answer these before instrumenting anything:
   - Calls: how many LLM calls per user action, on which routes, with which model aliases and tools.
   - Volume: requests per day and per minute at peak. Storage and alert thresholds depend on both.
   - Data: what the input and output contain (names, contact details, financial or health data, secrets).
   - Reader: who looks at the dashboard, and who gets paged.
   - Retention: how long metadata and content may be kept, and who may read them.
   If the team cannot say what the data contains, stop and ask. Report BLOCKED until someone answers.
2. **Inventory the calls.** List every place the app calls a model, with its route name, model alias, prompt file and tool list. Count them. A call that is not in the inventory is not monitored.
3. **Design the record.** Use `references/trace-schema.md`. Required fields: trace id, timestamp, prompt version, model, tokens in, tokens out, latency, cost, status, tool calls. Add refusal and feedback fields when the product has them.
4. **Instrument the client.** Generate the trace id at the edge, read usage from the provider response, compute cost from a dated price table, write the record in a `finally` block. Do not block the user on the write.
5. **Apply redaction before write.** Use `references/privacy-and-redaction.md`. Hash user ids with a salt kept out of the log. Redact emails, phone numbers, card numbers and secrets in any content field you keep.
6. **Set the dashboard and alerts.** Use `references/dashboards-and-alerts.md`. Start with the four alert numbers: error rate, p95 latency, cost, refusal rate. Write each alert with threshold, window, severity, owner role and first action.
7. **Set the review sample.** Draw traces after redaction, score them with the rubric, and log the failing patterns. Set the cadence.
8. **Check and fix.** Export a day of logs as JSON Lines and run `python -I scripts/check_traces.py traces.jsonl`. Fix every FAIL. Decide each WARN: fix it, or write down why it stays. Run again until there are no FAILs and the score is at least 90. Record the command and its output in the report.
9. **Prove the alerts fire.** Send one synthetic bad record in staging for each alert and check that the page or ticket arrives. Record the result.
10. **Review in two weeks.** Count alert fires, false alarms and the review findings. Change thresholds with the numbers in hand.

## Install
```sh
git clone https://github.com/mrigankad/llm-observability ~/.claude/skills/llm-observability
```
Restart Claude Code, then ask for it by name or run `/llm-observability`.

## Check the output
Every run ends with a checker pass. You can also run it yourself, no dependencies:
```sh
python scripts/check_traces.py scripts/examples/traces.bad.jsonl
```

## The rules (18)
| # | Rule |
|---|---|
| 1 | One trace id per request |
| 2 | Log the prompt version, never only the prompt text |
| 3 | Tokens come from the provider, not from character counts |
| 4 | Cost is computed at write time with a dated price table |
| 5 | Percentiles, not averages |
| 6 | Tool calls are part of the request |
| 7 | Refusals and empty outputs are their own status |
| 8 | Errors include retries |
| 9 | Feedback joins to the trace id |
| 10 | Sample outputs for review, after redaction |
| 11 | Alert on four numbers first |
| 12 | Thresholds come from a baseline |
| 13 | Each alert has an owner role and a first action |
| 14 | Redact before the write |
| 15 | Hash user ids with a salt kept out of the log |
| 16 | Check the log before trusting the dashboard |
| 17 | Compare by prompt version |
| 18 | Test the alert path once |

Full rules with examples are in [SKILL.md](SKILL.md).

## Repo layout
| Path | What |
|---|---|
| `SKILL.md` | the skill Claude loads |
| `references/dashboards-and-alerts.md` | dashboards and alerts |
| `references/privacy-and-redaction.md` | privacy and redaction |
| `references/trace-schema.md` | trace schema |
| `scripts/check_traces.py` | output checker |

## Part of a set
One of a family of Claude Code skills that ship with a checker and a designed README. See also [humanize](https://github.com/mrigankad/humanize).

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License
[MIT](LICENSE)
