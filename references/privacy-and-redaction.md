# Privacy and redaction for LLM logs

Trace logs are a second copy of user data. Treat them with the same rules as the database they came from. The default is to log metadata and not content. Content is added only where a stated purpose needs it, and it is redacted before it is written.

## 1. What counts as PII here

| Category | Examples | Where it shows up |
|---|---|---|
| Direct identifiers | names, email addresses, phone numbers, postal addresses, national id numbers | user inputs, model outputs, tool results |
| Account identifiers | user ids, session ids, device ids, order numbers | metadata fields, tool arguments |
| Financial | card numbers, bank account numbers, salary figures | inputs pasted by users, tool results |
| Health, sensitive | diagnoses, medication, religion, union membership | inputs and outputs in regulated products |
| Secrets | API keys, passwords, tokens, connection strings | prompts that embed credentials, tool arguments |
| Quasi-identifiers | rare job title plus city plus age | combined text |

The checker in this skill catches emails, phone-like numbers and Luhn-valid card numbers. It does not catch names, addresses or secrets in free text. Treat a clean checker run as a floor, not as proof of no PII.

## 2. Rules

1. Log metadata by default: ids, versions, tokens, cost, latency, status, tool names. Content is off unless a purpose is written down.
2. Hash user ids with a salt that is kept out of the log. Use the same salt for every record so per-user counts still work. Rotate the salt with a note in the change log.
3. Redact before write, not after. Once a raw value reaches the log store, it is in backups and in the index.
4. Replace matches with typed tokens, for example `<EMAIL>`, `<PHONE>`, `<CARD>`, `<NAME>`. Typed tokens keep the sentence readable for review.
5. Redact tool arguments and tool results with the same rules. Tool results often hold a whole customer record.
6. Strip secrets at the client. A key in a prompt is a leak even if the log is private.
7. Keep raw content only where the policy allows it, for a short period, in a restricted store.
8. Limit who can read content. Reviewers get redacted samples by default. Raw access needs a named purpose and an access log.
9. Retention: metadata for the length the business needs, content for the shortest period that serves review and debugging (for example 14 to 30 days), then delete.
10. Honour deletion requests. Be able to find all records for one user by hashed id and delete them.

## 3. Redaction patterns

These are starting patterns for the redactor. Test them on your own traffic before trusting them.

| Type | Pattern idea | Check |
|---|---|---|
| Email | local part, at sign, domain with a dot and two or more letters | Matches `name@example.com`, not `@handle` |
| Phone | optional plus or double zero, then 9 to 14 digits with spaces, dots, dashes or brackets | Ten or more digits in total; skip dates such as `2026-12-07` |
| Card number | 13 to 19 digits with optional spaces or dashes, passes the Luhn check | Luhn check avoids order numbers and reference codes |
| API key | known prefixes for your providers, plus long random strings near the words "key" or "token" | Few false positives on hashes and ids |
| Ids | your own id format, for example `ORD-` plus digits | Replace with `<ORDER_ID>` only if you need it hidden |

Names are hard. Use a named-entity model or a dictionary of your own customer names, and accept that it will miss some. Do not rely on a regex for names.

## 4. Sampling content for review

- Draw samples after redaction, not before.
- Store the sample with the trace id, the redaction version and the date.
- Keep the sample size small: 50 per prompt version per week (see `dashboards-and-alerts.md`).
- Do not sample refused traces without redaction. Refusals often contain the most sensitive input.

## 5. Checking the log

Run `check_traces.py` on a day of logs before the dashboard goes live. A WARN for PII-like values means a redaction step is missing or failing. Fix the writer, then re-run on a fresh day of logs. Do not only delete the flagged lines, because the same pattern will come back.

Example of a flagged record, with the value removed from the report:

```
WARN 3 record(s) hold PII-like values (card number, email, phone); lines 2, 3, 7. Values are not printed
```

## 6. Before and after

Before: `"input": "Reply to jane.doe@example-corp.test about the invoice."`
After: `"input": "Reply to <EMAIL> about the invoice."`

Before: `"user_id": "jane.doe@example-corp.test"`
After: `"user_id": "u-41c0e7aa19"` (salted hash)

## 7. Things that look safe and are not

- Timestamps plus route names plus rare job titles can identify a person.
- Model outputs repeat the input. Redacting the input without the output leaks the same data.
- Logs copied to a chat tool or a ticket for debugging are a second store. Share redacted excerpts only.
- Screenshots of the dashboard can show sample traces. Keep sample panels off screens shared outside the team.
