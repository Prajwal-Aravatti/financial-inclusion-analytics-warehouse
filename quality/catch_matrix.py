"""
Runs the dbt tests across diagnostic configurations and writes docs/test_results.md:
  no_units   - staging without the paise fix          -> tests that catch SP2
  no_dedup   - staging without the duplicate fix      -> tests that catch SP3
  no_orphans - staging without orphan quarantine      -> tests that catch SP4
  no_dates   - staging without DD-MM-YYYY parsing     -> tests that catch SP5
  no_dpd     - staging without FIFO DPD recomputation -> tests that catch SP6
  final      - full pipeline (dbt build)              -> delivered warehouse state
SP1 (missing month) is preserved as a real feed gap, so it warns in the final run.
"""
import json
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DBT = ROOT / "dbt_project"
SEEDED = json.loads((ROOT / "data" / "raw" / "seeded_issues.json").read_text(encoding="utf-8"))

RAW_DETECTORS = {
    "SP1": ["raw_branch_month_coverage", "branch_month_coverage"],
    "SP2": ["raw_payment_units_consistent"],
    "SP3": ["source_unique_raw_loans_loan_id", "source_unique_raw_repayments_digital_payment_id"],
    "SP4": ["raw_orphan_payments"],
    "SP5": ["raw_loan_date_format"],
    "SP6": ["raw_dpd_matches_schedule"],
}
ACTIONS = {
    "SP1": "Not imputed. Gap kept and flagged (warning test + `qa.qa_branch_month_completeness`), shown blank on the dashboard.",
    "SP2": "`stg_repayments` divides `branch_cash_system` amounts by 100 so every amount is in INR.",
    "SP3": "`stg_loans` and `stg_repayments` keep one canonical row per `loan_id` / `payment_id` (`qualify row_number() = 1`).",
    "SP4": "`stg_repayments` excludes unknown `loan_id`s; `qa.qa_quarantined_repayments` logs all 15 rows with `quarantine_reason`.",
    "SP5": "`stg_loans` parses mixed `DD-MM-YYYY` and ISO `YYYY-MM-DD` strings into a single `date` column.",
    "SP6": "`stg_loan_monthly` recomputes FIFO schedule DPD; `qa.qa_dpd_discrepancies` logs all 50 stale rows.",
}


def dbt(*args, vars_=None, check=True):
    cmd = ["dbt", *args, "--profiles-dir", "."]
    if vars_:
        cmd += ["--vars", json.dumps(vars_)]
    proc = subprocess.run(cmd, cwd=DBT, capture_output=True, text=True)
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command {' '.join(cmd)} failed:\n{proc.stdout}\n{proc.stderr}")
    return proc


def test_results(tag):
    src = DBT / "target" / "run_results.json"
    shutil.copy(src, DBT / "target" / f"run_results_{tag}.json")
    res = {}
    for r in json.loads(src.read_text(encoding="utf-8"))["results"]:
        if r["unique_id"].startswith("test."):
            res[r["unique_id"].split(".")[2]] = (r["status"], r.get("failures") or 0)
    return res


def experiment(tag, vars_):
    dbt("run", vars_=vars_, check=True)
    dbt("test", vars_=vars_, check=False)   # test failures are expected when a staging fix is disabled
    return test_results(tag)


def main():
    runs = {
        "SP2": experiment("no_units", {"fix_units": False}),
        "SP3": experiment("no_dedup", {"fix_duplicates": False}),
        "SP4": experiment("no_orphans", {"fix_orphans": False}),
        "SP5": experiment("no_dates", {"fix_dates": False}),
        "SP6": experiment("no_dpd", {"fix_dpd": False}),
    }
    dbt("build", check=False)
    final = test_results("final")
    hard_fails = [t for t, v in final.items() if v[0] in ("fail", "error")]
    if hard_fails:
        raise RuntimeError(f"Final dbt build has failing tests: {hard_fails}")

    bad = lambda s: s[0] in ("fail", "warn", "error")
    breaks = {
        sid: [t for t in run if bad(run[t]) and not bad(final.get(t, ("pass", 0)))]
        for sid, run in runs.items()
    }
    breaks["SP1"] = []
    passed_anyway = {sid: len(final) - len(set(RAW_DETECTORS[sid]) | set(breaks[sid])) for sid in RAW_DETECTORS}

    n = len(final)
    counts = {s: sum(1 for v in final.values() if v[0] == s) for s in ("pass", "warn", "fail", "error")}
    L = [
        "# Data-quality test results\n",
        f"{n} automated dbt tests. Final pipeline: **{counts['pass']} pass, {counts['warn']} warn, "
        f"{counts['fail'] + counts['error']} fail**. The {counts['warn']} warnings are the raw detectors for the seeded "
        "problems plus the preserved feed-coverage gap; they are set to `warn` so the build completes and records them.\n",
        "## Seeded problems: caught, missed, handled\n",
        "| seeded problem | caught on raw data by | tests that fail if the fix is removed | "
        "tests that did not notice it | action |",
        "|---|---|---|---|---|",
    ]
    for s in SEEDED:
        sid = s["id"]
        raw_hits = [f"`{t}` ({final[t][1]:,} rows)" for t in RAW_DETECTORS[sid] if t in final and bad(final[t])]
        brk = ", ".join(f"`{t}`" for t in sorted(breaks[sid])) or "none (no fix applied)"
        L.append(
            f"| **{sid}** {s['problem']}<br>{s['detail']} | {'<br>'.join(raw_hits) or 'MISSED'} | {brk} | "
            f"{passed_anyway[sid]} of {n} | {ACTIONS[sid]} |"
        )

    L += [
        "\n## Full test list\n",
        "Status in the final delivered pipeline (`PASS` / `WARN`) and across diagnostic runs with each staging fix disabled.\n",
        "| test | final | no_units | no_dedup | no_orphans | no_dates | no_dpd |",
        "|---|---|---|---|---|---|---|",
    ]
    fmt = lambda v: v[0].upper() + (f" ({v[1]:,})" if v[1] else "")
    for t in sorted(final):
        cols = [fmt(final[t])] + [fmt(runs[sid].get(t, ("-", 0))) for sid in ("SP2", "SP3", "SP4", "SP5", "SP6")]
        L.append(f"| `{t}` | " + " | ".join(cols) + " |")

    out = ROOT / "docs" / "test_results.md"
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"test_results.md written ({n} tests: {counts['pass']} pass, {counts['warn']} warn, {counts['fail']} fail)")


if __name__ == "__main__":
    main()
