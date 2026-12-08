# Trace schema

One JSON object per LLM request, written as one line of JSON Lines. A request that calls tools writes one trace record with the tool calls nested in it, and each tool call can also write its own span record with the same `trace_id`. The checker reads the trace records; span records use the same file with `"kind": "span"` and are skipped by the totals.

## 1. Required fields

| Field | Type | Rule | Why it is needed |
|---|---|---|---|
| `trace_id` | string | Unique per request. Generated at the edge, passed to every call. | Joins the request, its tool calls, retries and user feedback |
| `timestamp` | string | ISO 8601 with timezone, UTC preferred (`2026-12-07T11:30:00Z`) | Daily cost, time windows, ordering |
| `prompt_version` | string | Version of the prompt template, for example `v13`. Not the prompt text. | Compare outcomes before and after a prompt change |
| `model` | string | The provider's model id as returned, not the alias you asked for | Attribution of cost and quality to a real model |
| `tokens_in` | integer | From the provider's usage field, system prompt and context included | Cost and context-window pressure |
| `tokens_out` | integer | From the provider's usage field | Cost and output length |
| `latency_ms` | number | End-to-end time, from request sent to last token received | p50 and p95 |
| `cost_usd` | number | Computed when the record is written, from tokens and the price table | Cost per request and spikes |
| `status` | string | `ok` or `error` | Error rate |
| `tool_calls` | list | Each item is an object with at least `name`. Empty list when none. | Tool misuse, latency sources, failed calls |

## 2. Optional fields

| Field | Type | Notes |
|---|---|---|
| `refused` | boolean | True when the model declined the request. Count it separately from errors. |
| `feedback` | `"up"`, `"down"` or null | Joined later from the product. Null until a user acts. |
| `error_type` | string | Present when `status` is `error`: `timeout`, `rate_limit`, `schema_invalid`, `provider_5xx`. |
| `user_id` | string | A salted hash, never a name, email or phone. |
| `route` | string | Product surface or feature name, for filtering dashboards. |
| `input` and `output` | string | Sampled or redacted. See `privacy-and-redaction.md`. Leave out entirely when the policy says so. |

## 3. Example record

```json
{"trace_id":"tr-7f3a9c1e","timestamp":"2026-12-07T11:30:00Z","prompt_version":"v13","model":"model-b","tokens_in":1500,"tokens_out":400,"latency_ms":2600,"cost_usd":0.0062,"status":"ok","tool_calls":[{"name":"search_kb","ok":true,"latency_ms":310}],"refused":false,"feedback":null,"user_id":"u-41c0e7aa19","route":"ticket-summary"}
```

The cost check: 1,500 input tokens at 2.00 per million is 0.0030, and 400 output tokens at 8.00 per million is 0.0032, so `cost_usd` is 0.0062. Store the price table version next to the cost if prices change during the log's life.

## 4. Span records

A span is a step inside a request: a retrieval, a tool call, a re-ask after a schema failure. Span fields:

- `trace_id` (same as the parent request), `span_id` (unique), `parent_span_id` (optional), `kind`: `"span"`, `name`, `started_at`, `latency_ms`, `status`.
- Never put raw tool output into the span if it can hold personal data. Store its size and a hash.

Keep the trace and its spans in the same log, so one query returns the full request.

## 5. What to log, what not to log

Log:
- Every field in section 1, for every request. No sampling on these.
- Retries as separate attempts with their own status, so the error rate counts what users saw.
- The model id the provider returned, which can differ from the alias requested.

Do not log:
- Secrets: API keys, session tokens, passwords, connection strings. Strip them at the client before the trace is written.
- Full prompts and outputs by default. Sample them under the policy in `privacy-and-redaction.md`.
- Free-text user identifiers.

## 6. Writing the record

1. Generate `trace_id` at the request edge. Reuse an incoming id if the caller sends one, otherwise make one.
2. Read `tokens_in` and `tokens_out` from the response usage field. If the provider does not return usage on a stream, count after the stream closes.
3. Compute `cost_usd` from the price table for that `model` on that date.
4. Write the record in a `finally` block, so timeouts and errors also produce a record.
5. Write to an append-only file or a log pipeline. Do not block the user response on the write; drop to a local buffer on failure and count the drops.

## 7. Versioning

The schema has a `schema` field in newer logs, for example `"schema":"llm-trace/1"`. When a field changes meaning, bump the version and keep the old reader working for one release. The checker reads the fields in section 1 and ignores extras.
