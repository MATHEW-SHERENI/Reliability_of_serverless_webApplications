"""Final reproducibility check: fresh runs of a cell against the reported cell."""
import csv

from analysis.reproduce_check import CHECKED, check_cell, describe, new_rows

REFERENCE = [{"configuration": "Retry", "condition": "C4",
              **{f"{m}_{p}": v for m, values in {
                  "error_rate": (0.0103, 0.0087, 0.0113), "read_error_rate": (0.0002, 0.0001, 0.0004),
                  "p95_ms": (145.0, 139.0, 151.0), "p99_ms": (420.0, 400.0, 450.0),
                  "mean_attempts": (1.10, 1.09, 1.11), "cost_per_1000_usd": (0.00202, 0.00201, 0.00203),
                  "slo_compliant_share": (1 / 3, 0.0, 2 / 3)}.items()
                 for p, v in zip(("median", "min", "max"), values)}}]


def run(k, **changes):
    values = {"error_rate": 0.0101, "read_error_rate": 0.0002, "p95_ms": 147.0, "p99_ms": 430.0,
              "mean_attempts": 1.10, "cost_per_1000_usd": 0.00202, "slo_compliant_share": 1 / 3}
    values.update(changes)
    return {"run_id": f"r{k}", "configuration": "Retry", "condition": "C4", "control": False, **values}


def test_overlapping_ranges_reproduce_the_cell():
    # error rates 0.95, 1.01, 1.10, 0.99, 1.20 %: median 1.01 % inside 0.87-1.13 %, and the
    # new range 0.95-1.20 % overlaps it although one run lies above the reported maximum
    rows = [run(k, error_rate=e) for k, e in enumerate([0.0095, 0.0101, 0.0110, 0.0099, 0.0120])]
    results = check_cell(rows, REFERENCE)
    error = next(r for r in results if r["metric"] == "error_rate")
    assert error["new"] == (0.0101, 0.0095, 0.0120)
    assert error["median_inside"] and error["overlap"]
    lines, reproduced = describe(results)
    assert reproduced and len(results) == len(CHECKED)
    assert lines[-1] == "5 new runs: cell reproduced: every new range overlaps the reported one"


def test_one_metric_apart_fails_the_check():
    # p95 of 200-210 ms against 139-151 ms: ranges apart, so the cells differ
    rows = [run(k, p95_ms=p) for k, p in enumerate([200.0, 204.0, 210.0, 202.0, 206.0])]
    lines, reproduced = describe(check_cell(rows, REFERENCE))
    assert not reproduced
    assert any("p95_ms" in line and line.endswith("DIFFERENT") for line in lines)
    assert lines[-1] == "5 new runs: cell NOT reproduced"


def test_a_cell_missing_from_the_report_is_not_reproduced():
    rows = [dict(run(k), condition="C5") for k in range(5)]
    results = check_cell(rows, REFERENCE)
    assert all(not r["overlap"] for r in results)
    assert not describe(results)[1]


def test_new_rows_reads_reproduce_experiments_without_controls(tmp_path):
    folder = tmp_path / "reproduce-20261130T170000Z"
    folder.mkdir()
    (tmp_path / "full-s1-20261118T191746Z").mkdir()          # another experiment: ignored
    with open(folder / "metrics.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["run_id", "configuration", "condition", "control",
                                               "error_rate"])
        writer.writeheader()
        writer.writerow({"run_id": "a", "configuration": "Retry", "condition": "C4",
                         "control": "False", "error_rate": "0.01"})
        writer.writerow({"run_id": "b", "configuration": "Retry", "condition": "C4",
                         "control": "True", "error_rate": "0.02"})
    rows = new_rows(tmp_path)
    assert [r["run_id"] for r in rows] == ["a"] and rows[0]["error_rate"] == 0.01
