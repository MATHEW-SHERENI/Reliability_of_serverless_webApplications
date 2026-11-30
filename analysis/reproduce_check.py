"""Final reproducibility check (midterm Table 6): does a fresh run of a cell match the report?

The plan experiments/reproduce.json runs one cell of the full experiment (C4 Retry)
five times from a fresh clone and a fresh deployment. This script compares those
five runs with the same cell in the full experiment's summary, metric by metric,
using the project's own rule (midterm Section 4.6): two cells differ only if
their ranges of five runs do not overlap. The cell is reproduced when no metric
differs, that is, when every new range overlaps the reported one.

    make reproduce-check REF=<path to the full experiment's summary.csv>

Prints one line per metric and exits with 1 if the cell was not reproduced.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from analysis.plot_run import read_csv  # noqa: E402
from analysis.summarize import median_range, ranges_overlap  # noqa: E402

# The outcomes the report's tables and the SLO matrix rest on for this cell.
CHECKED = (("error_rate", 100, "%", 2), ("read_error_rate", 100, "%", 3),
           ("p95_ms", 1, "ms", 1), ("p99_ms", 1, "ms", 1), ("mean_attempts", 1, "", 3),
           ("cost_per_1000_usd", 1000, "10^-3 $", 3), ("slo_compliant_share", 100, "%", 0))


def new_rows(results):
    """Per-run metrics of every reproduce experiment in results (control runs left out)."""
    rows = []
    for folder in sorted(Path(results).glob("reproduce-*Z")):
        metrics = folder / "metrics.csv"
        if metrics.exists():
            rows += [r for r in read_csv(metrics) if not r.get("control")]
    return rows


def check_cell(rows, reference):
    """One result per (configuration, condition, metric): the new runs' median and
    range, the reported median and range, and whether the ranges overlap."""
    cells = {(c["configuration"], c["condition"]): c for c in reference}
    results = []
    for key in sorted({(r["configuration"], r["condition"]) for r in rows}):
        ref = cells.get(key)
        mine = [r for r in rows if (r["configuration"], r["condition"]) == key]
        for metric, *_ in CHECKED:
            new = median_range([r.get(metric) for r in mine])
            old = (None, None, None) if ref is None else (
                ref.get(f"{metric}_median"), ref.get(f"{metric}_min"), ref.get(f"{metric}_max"))
            known = None not in new and None not in old
            results.append({"configuration": key[0], "condition": key[1], "metric": metric,
                            "runs": len(mine), "new": new, "reported": old,
                            "median_inside": known and old[1] <= new[0] <= old[2],
                            "overlap": known and ranges_overlap(new[1:], old[1:])})
    return results


def describe(results):
    """Lines for the terminal and the verdict (True if every metric overlaps)."""
    style = {metric: (scale, unit, digits) for metric, scale, unit, digits in CHECKED}
    lines = []
    for r in results:
        scale, unit, digits = style[r["metric"]]

        def show(cell):
            if None in cell:
                return "n/a"
            m, lo, hi = (v * scale for v in cell)
            return f"{m:.{digits}f} ({lo:.{digits}f}-{hi:.{digits}f}) {unit}".rstrip()
        verdict = "same" if r["overlap"] else "DIFFERENT"
        lines.append(f"{r['configuration']} {r['condition']} {r['metric']:20s} "
                     f"new {show(r['new']):28s} reported {show(r['reported']):28s} {verdict}")
    reproduced = bool(results) and all(r["overlap"] for r in results)
    runs = results[0]["runs"] if results else 0
    lines.append(f"{runs} new runs: " + ("cell reproduced: every new range overlaps the reported one"
                                         if reproduced else "cell NOT reproduced"))
    return lines, reproduced


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--reference", default=str(ROOT / "results/full-summary/summary.csv"),
                        help="the full experiment's summary.csv")
    parser.add_argument("--results", default=str(ROOT / "results"))
    args = parser.parse_args()
    if not Path(args.reference).exists():
        print(f"no reference summary at {args.reference}; pass REF=<path to summary.csv>")
        return 1
    rows = new_rows(args.results)
    if not rows:
        print("no reproduce experiment in results/; run make experiment PLAN=experiments/reproduce.json")
        return 1
    lines, reproduced = describe(check_cell(rows, read_csv(args.reference)))
    print("\n".join(lines))
    return 0 if reproduced else 1


if __name__ == "__main__":
    sys.exit(main())
