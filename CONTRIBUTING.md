# Contributing

## Changing a check
1. Edit the check in `scripts/check_traces.py`. Each check gives one status: OK, WARN or FAIL.
2. Update the rule in `SKILL.md` and the field table in `references/trace-schema.md` if a field or its type changed.
3. Run the checker on both samples. The sample must still score 100 and the bad one must still fail.

## Adding a required field
Add it to `REQUIRED` and to `field_problems`, then update the required table in `references/trace-schema.md`. A new required field makes old logs fail, so say so in the change note and give the migration.

## Testing
```sh
python -I scripts/check_traces.py scripts/examples/traces.sample.jsonl
python -I scripts/check_traces.py scripts/examples/traces.bad.jsonl
```

## PII patterns
Patterns live in `EMAIL_RE`, `PHONE_RE` and `CARD_RE`. Test a change on the bad sample and on a set of ordinary log lines (dates, ids, token counts) to check for false positives. Never print a matched value in a message.

## Style
Plain words. No em or en dashes in skill text, examples or the checker's messages. Keep checker output to ASCII so it prints on any console. Sample data is generated or invented and names no company or person.
