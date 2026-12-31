"""Compare deadline outcomes for two runs of the same requests."""

import argparse
import csv
from collections import Counter, defaultdict
from dataclasses import dataclass

HEADER = ["request_id", "cohort", "status", "latency_ms"]


@dataclass(frozen=True)
class Result:
    cohort: str
    status: str
    latency: int

    def met(self, deadline):
        return self.status == "ok" and self.latency <= deadline

    def __str__(self):
        return f"{self.status} {self.latency}ms"


def nonnegative_int(value):
    if not value.isascii() or not value.isdecimal():
        raise ValueError("expected a nonnegative integer")
    return int(value)


def read_run(path, label):
    results = {}
    try:
        with open(path, encoding="utf-8-sig", newline="") as stream:
            rows = csv.reader(stream, strict=True)
            if next(rows, None) != HEADER:
                raise ValueError(f"{label}: expected header {','.join(HEADER)}")
            for row in rows:
                where = f"{label} line {rows.line_num}"
                if len(row) != len(HEADER):
                    raise ValueError(f"{where}: expected four fields")
                key, cohort, status, latency = row
                for name, value in (("request_id", key), ("cohort", cohort)):
                    if not value.isprintable() or not value or value.strip() != value:
                        raise ValueError(f"{where}: invalid {name}")
                if key in results:
                    raise ValueError(f"{where}: duplicate request_id {key!a}")
                if status not in ("ok", "error", "timeout"):
                    raise ValueError(f"{where}: expected ok, error or timeout")
                try:
                    elapsed = nonnegative_int(latency)
                except ValueError:
                    raise ValueError(f"{where}: invalid latency_ms") from None
                results[key] = Result(cohort, status, elapsed)
    except OSError as exc:
        raise ValueError(f"{label}: {exc.strerror}") from None
    except UnicodeError:
        raise ValueError(f"{label}: expected UTF-8") from None
    except csv.Error:
        raise ValueError(f"{label} line {rows.line_num}: malformed CSV") from None
    if not results:
        raise ValueError(f"{label}: no requests")
    return results


def compare(baseline, candidate, deadline):
    for run, other, label in (
        (baseline, candidate, "candidate"),
        (candidate, baseline, "baseline"),
    ):
        missing = run.keys() - other.keys()
        if missing:
            raise ValueError(f"{label}: missing request_id {min(missing)!a}")

    groups = defaultdict(Counter)
    changes = []
    for key in sorted(baseline):
        before, after = baseline[key], candidate[key]
        if before.cohort != after.cohort:
            raise ValueError(f"cohort changed for request_id {key!a}")
        met_before, met_after = before.met(deadline), after.met(deadline)
        groups[before.cohort][met_before, met_after] += 1
        if met_before != met_after:
            direction = "new miss" if met_before else "recovery"
            changes.append(
                f"{direction}  id={key!a} cohort={before.cohort!a}  {before} -> {after}"
            )
    return groups, changes


def report(groups, changes, deadline, budget):
    total = Counter()
    for counts in groups.values():
        total.update(counts)

    def show(counts, label):
        print(
            f"{counts.total():7} {counts[True, True]:9} {counts[True, False]:9} "
            f"{counts[False, True]:9} {counts[False, False]:10}  {label}"
        )

    print(f"Deadline: {deadline}ms (inclusive)")
    print("      N  met->met met->miss miss->met miss->miss  cohort")
    show(total, "ALL")
    for cohort in sorted(groups):
        show(groups[cohort], ascii(cohort))
    for change in changes:
        print(change)
    new_misses = total[True, False]
    failed = new_misses > budget
    print(f"{'FAIL' if failed else 'PASS'}  new misses={new_misses}  budget={budget}")
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument(
        "--deadline-ms",
        type=nonnegative_int,
        required=True,
        help="inclusive deadline in milliseconds",
    )
    parser.add_argument(
        "--budget",
        type=nonnegative_int,
        default=0,
        help="maximum number of new misses allowed (default 0)",
    )
    args = parser.parse_args()
    try:
        baseline = read_run(args.baseline, "baseline")
        candidate = read_run(args.candidate, "candidate")
        groups, changes = compare(baseline, candidate, args.deadline_ms)
    except ValueError as exc:
        parser.error(str(exc))
    return report(groups, changes, args.deadline_ms, args.budget)


if __name__ == "__main__":
    raise SystemExit(main())
