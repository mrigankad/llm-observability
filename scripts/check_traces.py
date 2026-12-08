#!/usr/bin/env python3
"""Validate an LLM trace log written as JSON Lines (one record per request).

Usage:
    python check_traces.py traces.jsonl
    python check_traces.py traces.jsonl --p95-budget-ms 3000 --error-budget 0.02 --refusal-budget 0.05

Required fields per record: trace_id (string), timestamp (ISO 8601), prompt_version (string),
model (string), tokens_in (integer), tokens_out (integer), latency_ms (number),
cost_usd (number), status ("ok" or "error"), tool_calls (list of objects with a "name").
Optional: refused (true/false), feedback ("up", "down" or null), error_type (string),
user_id (should be a hash, not a name or email), input and output (text, scanned for PII).
Records with "kind": "span" are skipped and counted; totals use trace records only.

Checks: file readable, every line is a JSON object, required fields and types, unique
trace ids, p95 latency budget, error rate budget, refusal rate budget, cost spike (last
day against the median of earlier days; needs 3 or more days), PII-like values in any
text field. PII values are never printed; the report gives only the line number and type.

The report prints totals (records, tokens in and out, cost in USD, cost per 1k requests,
p50 and p95 latency, error and refusal rates), then OK, WARN, FAIL and INFO lines.
Exit code is always 0. Score: OK counts 1, WARN counts 0.5, FAIL counts 0, divided by
the number of checks run.
"""
import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime

REQUIRED = ["trace_id", "timestamp", "prompt_version", "model", "tokens_in",
            "tokens_out", "latency_ms", "cost_usd", "status", "tool_calls"]
NOT_SCANNED = {"trace_id", "timestamp", "prompt_version", "model", "status",
               "error_type", "user_id", "feedback"}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE_RE = re.compile(r"(?<![\w.])(?:\+|00)?\d[\d\s().-]{7,18}\d(?![\w.])")
CARD_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
POINTS = {"OK": 1.0, "WARN": 0.5, "FAIL": 0.0}


class Parser(argparse.ArgumentParser):
    """Argument errors print a FAIL line and still exit 0."""

    def error(self, message):
        print(f"FAIL usage: {message}")
        sys.exit(0)


class Report:
    def __init__(self):
        self.checks = []

    def add(self, status, message):
        self.checks.append((status, message))

    def score(self):
        if not self.checks:
            return 0
        total = sum(POINTS[status] for status, _ in self.checks)
        return round(100 * total / len(self.checks))

    def print_checks(self):
        for status, message in self.checks:
            print(f"{status:<4} {message}")


def is_number(value):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and math.isfinite(value))


def is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def non_empty(value):
    return isinstance(value, str) and value.strip() != ""


def parse_ts(text):
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def percentile(values, pct):
    """Nearest-rank percentile: the value at rank ceil(pct/100 * n)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = max(1, math.ceil(pct / 100 * len(ordered)))
    return ordered[rank - 1]


def field_problems(rec):
    problems = []
    for key in REQUIRED:
        if key not in rec:
            problems.append(f"missing {key}")
    for key in ("trace_id", "prompt_version", "model"):
        if key in rec and not non_empty(rec[key]):
            problems.append(f"{key} must be a non-empty string")
    if "timestamp" in rec and parse_ts(rec["timestamp"]) is None:
        problems.append("timestamp is not ISO 8601")
    for key in ("tokens_in", "tokens_out"):
        if key in rec and (not is_int(rec[key]) or rec[key] < 0):
            problems.append(f"{key} must be an integer, 0 or more")
    for key in ("latency_ms", "cost_usd"):
        if key in rec and (not is_number(rec[key]) or rec[key] < 0):
            problems.append(f"{key} must be a number, 0 or more")
    if "status" in rec and rec["status"] not in ("ok", "error"):
        problems.append('status must be "ok" or "error"')
    if "tool_calls" in rec:
        calls = rec["tool_calls"]
        if not isinstance(calls, list) or any(
                not isinstance(c, dict) or not non_empty(c.get("name")) for c in calls):
            problems.append("tool_calls must be a list of objects with a name")
    if "refused" in rec and not isinstance(rec["refused"], bool):
        problems.append("refused must be true or false")
    if "feedback" in rec and rec["feedback"] not in ("up", "down", None):
        problems.append('feedback must be "up", "down" or null')
    return problems


def iter_strings(value, key=None):
    if key in NOT_SCANNED:
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from iter_strings(v, k)
    elif isinstance(value, list):
        for v in value:
            yield from iter_strings(v, key)


def luhn_ok(digits):
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0


def pii_kinds(text):
    kinds = set()
    if EMAIL_RE.search(text):
        kinds.add("email")
    for m in PHONE_RE.finditer(text):
        if 10 <= len(re.sub(r"\D", "", m.group(0))) <= 15:
            kinds.add("phone")
            break
    for m in CARD_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and luhn_ok(digits):
            kinds.add("card number")
            break
    return kinds


def load(path, report):
    try:
        with open(path, encoding="utf-8") as handle:
            lines = handle.readlines()
    except OSError as exc:
        report.add("FAIL", f"cannot read {path}: {exc.strerror}")
        return None
    report.add("OK", f"file readable: {len(lines)} lines")
    records, broken, spans = [], [], 0
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            broken.append(number)
            continue
        if not isinstance(rec, dict):
            broken.append(number)
        elif rec.get("kind") == "span":
            spans += 1
        else:
            records.append((number, rec))
    if spans:
        print(f"INFO {spans} span record(s) skipped; totals use trace records only")
    if broken:
        report.add("FAIL", f"{len(broken)} line(s) are not JSON objects; lines "
                   + ", ".join(str(n) for n in broken[:10]))
    else:
        report.add("OK", "every line is a JSON object")
    return records


def run(args, report):
    records = load(args.path, report)
    if records is None:
        return
    if not records:
        report.add("FAIL", "no records to check")
        return

    problems = {n: field_problems(rec) for n, rec in records}
    bad = [(n, p) for n, p in problems.items() if p]
    if bad:
        first_line, first_problems = bad[0]
        report.add("FAIL", f"{len(bad)} record(s) fail the schema; first is line "
                   f"{first_line}: {first_problems[0]}")
    else:
        report.add("OK", f"all {len(records)} records have the required fields and types")

    good = [rec for n, rec in records if not problems[n]]
    if not good:
        report.add("FAIL", "no valid records left for totals")
        return

    ids = Counter(rec["trace_id"] for rec in good)
    duplicates = sum(count - 1 for count in ids.values() if count > 1)
    if duplicates:
        report.add("WARN", f"{duplicates} duplicate trace_id value(s); each request needs its own id")
    else:
        report.add("OK", "trace_id values are unique")

    latencies = [float(r["latency_ms"]) for r in good]
    p50 = percentile(latencies, 50)
    p95 = percentile(latencies, 95)
    tokens_in = sum(r["tokens_in"] for r in good)
    tokens_out = sum(r["tokens_out"] for r in good)
    cost = sum(float(r["cost_usd"]) for r in good)
    errors = sum(1 for r in good if r["status"] == "error")
    refusals = sum(1 for r in good if r.get("refused") is True)
    count = len(good)
    error_rate = errors / count
    refusal_rate = refusals / count

    print("Totals")
    print(f"  records          {count}")
    print(f"  tokens in        {tokens_in}")
    print(f"  tokens out       {tokens_out}")
    print(f"  cost USD         {cost:.4f}")
    print(f"  cost per 1k req  {cost / count * 1000:.2f}")
    print(f"  latency p50      {p50:.0f} ms")
    print(f"  latency p95      {p95:.0f} ms")
    print(f"  error rate       {error_rate:.4f}")
    print(f"  refusal rate     {refusal_rate:.4f}")
    versions = Counter(r["prompt_version"] for r in good)
    print("  prompt versions  " + ", ".join(f"{v} ({c})" for v, c in sorted(versions.items())))
    print()

    if p95 <= args.p95_budget_ms:
        report.add("OK", f"p95 latency {p95:.0f} ms is within the {args.p95_budget_ms:.0f} ms budget")
    else:
        report.add("WARN", f"p95 latency {p95:.0f} ms is over the {args.p95_budget_ms:.0f} ms budget")

    if error_rate <= args.error_budget:
        report.add("OK", f"error rate {error_rate:.4f} is within the {args.error_budget} budget")
    else:
        report.add("WARN", f"error rate {error_rate:.4f} is over the {args.error_budget} budget")

    if refusal_rate <= args.refusal_budget:
        report.add("OK", f"refusal rate {refusal_rate:.4f} is within the {args.refusal_budget} budget")
    else:
        report.add("WARN", f"refusal rate {refusal_rate:.4f} is over the {args.refusal_budget} budget")

    daily = defaultdict(float)
    for r in good:
        ts = parse_ts(r["timestamp"])
        if ts is not None:
            daily[ts.date().isoformat()] += float(r["cost_usd"])
    if len(daily) >= 3:
        days = sorted(daily)
        baseline = statistics.median(daily[d] for d in days[:-1])
        last = daily[days[-1]]
        if baseline > 0 and last > 2 * baseline:
            report.add("WARN", f"cost on {days[-1]} is {last / baseline:.1f} times the median "
                       "of earlier days; drop a partial last day if that is the cause")
        else:
            report.add("OK", f"no cost spike: last day {days[-1]} is within 2 times the median")
    else:
        print(f"INFO cost spike check skipped: {len(daily)} day(s) of data, needs 3 or more")

    flagged = []
    for n, rec in records:
        kinds = set()
        for text in iter_strings(rec):
            kinds |= pii_kinds(text)
        if kinds:
            flagged.append((n, sorted(kinds)))
    if flagged:
        kinds_seen = sorted({k for _, ks in flagged for k in ks})
        lines = ", ".join(str(n) for n, _ in flagged[:10])
        report.add("WARN", f"{len(flagged)} record(s) hold PII-like values ({', '.join(kinds_seen)}); "
                   f"lines {lines}. Values are not printed")
    else:
        report.add("OK", "no PII-like values in text fields")


def main():
    parser = Parser(description="Validate an LLM trace log (JSON Lines).")
    parser.add_argument("path", help="traces.jsonl, one JSON object per line")
    parser.add_argument("--p95-budget-ms", type=float, default=3000.0,
                        help="p95 latency budget in ms (default 3000)")
    parser.add_argument("--error-budget", type=float, default=0.02,
                        help="error rate budget as a fraction (default 0.02)")
    parser.add_argument("--refusal-budget", type=float, default=0.05,
                        help="refusal rate budget as a fraction (default 0.05)")
    args = parser.parse_args()

    report = Report()
    try:
        run(args, report)
    except Exception as exc:  # report the problem; the exit code stays 0
        report.add("FAIL", f"checker error: {exc}")
    report.print_checks()
    print(f"Score: {report.score()}/100")
    return 0


if __name__ == "__main__":
    sys.exit(main())
