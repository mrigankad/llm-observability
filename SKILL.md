---
name: llm-observability
description: |
  Sets up tracing and monitoring for an LLM app: a trace id per request, prompt version, model, tokens in and out, latency, cost, tool calls and user feedback.
  Covers sampled output review, dashboards, alerts on error rate, cost spikes, p95 latency and refusal rate, and redaction of PII before logs are written.
  Use when someone says "trace our LLM calls", "LLM monitoring", "observability for the model", "why did cost jump", "log prompts safely", "LLM dashboard", or "alert on model errors".
metadata:
  version: "1.0.0"
---

# LLM observability

## Why it exists
An LLM feature fails in ways a normal API does not. The status code is 200 while the answer is wrong, the cost doubles after a prompt gets longer, the p95 creeps up when one tool slows down, and the refusal rate rises after a policy edit that nobody linked to the feature. Without a trace per request and the numbers attached to it, the team finds out from a customer or from the invoice.

Three things make monitoring useful:
- **Each request is traceable.** One id links the prompt version, the model, the tokens, the tool calls, the retries and the user's feedback.
- **The numbers have thresholds and owners.** An alert with no threshold is a chart. An alert with no owner is noise.
- **The log is safe to keep.** Logs that hold raw personal data become a second copy of the database with weaker controls. Redaction happens before the write.

## Working rules
- Log metadata first. Content is logged only for a stated purpose, redacted, and kept for a short time.
- Every number needs a unit, a window and a percentile where it is a latency.
- Thresholds start from a measured baseline from the first two weeks, and the baseline is written next to the rule.
- Each alert names an owner role and has a one-line runbook.
- Sampling for human review is part of monitoring. Numbers alone miss wrong answers that look well formed.
- Plain words. No em or en dashes in the config, the dashboard titles or the runbooks.

## How to work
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

## Output spec
- `trace-schema` in the codebase: the record shape with types and one example.
- Instrumentation at the single LLM client wrapper, not at every call site.
- Dashboard definition: panels, windows and units, as listed in `references/dashboards-and-alerts.md`.
- Alert rules: a table with threshold, window, severity, owner role and runbook line.
- Redaction config: the pattern list and the salt source, with the salt held outside the log.
- Checker output: totals, the OK, WARN and FAIL lines, and the score. Shape of the output, from `scripts/examples/traces.bad.jsonl`:

  ```
  Totals
    records          4
    latency p95      3400 ms
    refusal rate     0.2500
  FAIL 1 line(s) are not JSON objects; lines 6
  WARN p95 latency 3400 ms is over the 3000 ms budget
  WARN 3 record(s) hold PII-like values (card number, email, phone); lines 2, 3, 7. Values are not printed
  Score: 56/100
  ```

- Status line at the end: DONE, DONE_WITH_CONCERNS or BLOCKED.

## 1. One trace id per request
Generate the id at the edge and pass it to every call, retry and tool step. Reuse an incoming id from the caller if one exists.
Before: each model call logs its own id, so a user's request cannot be followed through its retries.
After: one `trace_id` on the request, the model call, each retry and each tool span.

## 2. Log the prompt version, never only the prompt text
A version label makes before and after comparisons possible. The text is large, changes often and carries sensitive content.
Before: `"prompt": "You are a helpful assistant that..."` for every record.
After: `"prompt_version": "v13"`, with the template stored in version control.

## 3. Tokens come from the provider, not from character counts
The provider's usage field is the number you pay for. Character estimates drift as prompts change.
Good: `tokens_in` read from the response usage, including the system prompt and retrieved context.

## 4. Cost is computed at write time with a dated price table
Cost stored with the record never has to be recalculated. Keep the price table version so a price change does not rewrite history.
Worked example: 1,500 input tokens at 2.00 per million is 0.0030; 400 output tokens at 8.00 per million is 0.0032; `cost_usd` = 0.0062.

## 5. Percentiles, not averages
Average latency hides the slow tail. Report p50 and p95, and alert on p95.
Before: "mean latency 900 ms, looks fine."
After: "p50 1,445 ms, p95 2,284 ms over 100 requests; budget 3,000 ms."

## 6. Tool calls are part of the request
A slow or failing tool is the usual reason a request is slow or wrong. Record each call with name, status and latency, as a span under the same trace id.
Good: `"tool_calls":[{"name":"search_kb","ok":true,"latency_ms":310}]`.

## 7. Refusals and empty outputs are their own status
A refusal is a 200 response with no answer. Count it separately from errors, so the error rate stays honest and the refusal rate can alert on its own.

## 8. Errors include retries
Log each attempt. The error rate that matters is what the user saw, so count the final outcome for the user and keep the attempts for debugging.

## 9. Feedback joins to the trace id
Thumbs up and down arrive later. Store them against the trace id so quality can be split by prompt version and route.

## 10. Sample outputs for review, after redaction
Numbers do not show a wrong answer that looks well formed. Draw 50 traces per prompt version per week, score them on correctness, format and policy, and turn confirmed failures into eval items.

## 11. Alert on four numbers first
Error rate, p95 latency, daily cost against the 7-day median, and refusal rate. Add more only when an alert has a clear action.
Before: twenty alerts on every metric, most of them ignored.
After: four alerts, each with a threshold, a window, an owner role and a runbook line.

## 12. Thresholds come from a baseline
A threshold picked from a guess fires too often or never. Measure two weeks, set the threshold above normal variation, and write the baseline next to it.

## 13. Each alert has an owner role and a first action
Owner is a role such as "on-call engineer" or "product owner", not a person and not "team". The first action is one line: the check to run before anyone escalates.

## 14. Redact before the write
Once raw personal data reaches the log store, it is in backups and indexes. Redact in the client, then write.
Before: `"input": "Reply to jane.doe@example-corp.test about the invoice."`
After: `"input": "Reply to <EMAIL> about the invoice."`

## 15. Hash user ids with a salt kept out of the log
A per-user count still works with a stable salted hash. A raw email or name as an id does not belong in the log at all.

## 16. Check the log before trusting the dashboard
Run the checker on a real day of logs. Schema FAILs mean the writer is wrong. PII WARNs mean redaction is missing. Fix the writer, then re-check on a fresh day.

## 17. Compare by prompt version
Every prompt release gets its own line on the dashboard. Error rate, feedback and refusals before and after the release are the first evidence of a regression.

## 18. Test the alert path once
A rule that has never fired may not reach a pager. Send one synthetic bad record in staging and confirm the page or ticket arrives.

## When not to act
- The app makes no LLM calls, or only one call that is tested offline. A metrics line per call is enough; a full stack is more than the task needs.
- The team wants to log full prompts and outputs with no redaction and no retention limit. Say no in writing, and offer metadata plus sampled, redacted content.
- The data includes regulated health or financial records and no privacy owner has signed off. Stop at the design step.
- The user only wants a prompt rewrite. Monitoring is a separate job; say so and offer it as a follow-up.
- A vendor's hosted tracing product is already in place and covers the fields in section 1. Map the fields onto it and check the mapping with the checker, instead of building a second store.

## What to return
- Status line: DONE, DONE_WITH_CONCERNS (with each concern) or BLOCKED (with the missing input).
- The record schema and the instrumentation point, with file paths.
- The alert table: threshold, window, severity, owner role.
- The checker command, its output lines, and the score, for example "Score: 94/100", with each WARN kept and why.
- Evidence of the alert test: the synthetic record and the page or ticket received.
- Open questions that block a decision, each with the decision it blocks.

## References
- `references/trace-schema.md`: required and optional fields, an example record, span layout, what to log and what not to log.
- `references/dashboards-and-alerts.md`: dashboard panels, alert rules with thresholds, alert hygiene, review sampling and feedback.
- `references/privacy-and-redaction.md`: PII categories, redaction rules, redaction patterns, retention and deletion, and the before and after examples.
- `scripts/check_traces.py`: dependency-free checker for a JSON Lines trace log. It reports totals, p50 and p95 latency, error and refusal rates, cost spike, duplicate ids and PII-like values without printing them. Run `python -I scripts/check_traces.py traces.jsonl`. Samples are in `scripts/examples/`: `traces.sample.jsonl` scores 100, `traces.bad.jsonl` scores in the 50s.
