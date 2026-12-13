#!/usr/bin/env python3
"""
Sanity check of the QuixBugs dataset: run QuixBugs' own tests on the buggy and the
fixed version of every program, one program at a time, so that an endless loop in one
buggy program cannot stop the whole run.

Usage (from the quixtriage folder, with the virtual environment active):
    python check_quixbugs.py ../QuixBugs

Writes quixbugs_check.csv and prints a summary for the paper's Dataset section.
"""
import csv, re, subprocess, sys
from pathlib import Path

PER_FILE_TIMEOUT = 60     # seconds for one program's whole test file; longer = endless loop


def run(qb, test_file, correct):
    cmd = [sys.executable, "-m", "pytest", str(test_file.relative_to(qb)), "-q", "-p", "no:cacheprovider"] + (["--correct"] if correct else [])
    try:
        r = subprocess.run(cmd, cwd=qb, capture_output=True, text=True, timeout=PER_FILE_TIMEOUT)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "passed": 0, "failed": 0, "skipped": 0}
    out = r.stdout + r.stderr
    counts = {k: int(m.group(1)) if (m := re.search(rf"(\d+) {k}", out)) else 0
              for k in ("passed", "failed", "skipped", "error")}
    counts["failed"] += counts.pop("error")
    if counts["failed"]:
        status = "fails"
    elif counts["passed"]:
        status = "passes"
    else:
        status = "no tests ran"
    return {"status": status, **counts}


def main():
    if len(sys.argv) != 2:
        sys.exit("Usage: python check_quixbugs.py PATH_TO_QUIXBUGS")
    qb = Path(sys.argv[1]).expanduser().resolve()
    tests = sorted((qb / "python_testcases").glob("test_*.py"))
    if not tests:
        sys.exit(f"No python_testcases/test_*.py found under {qb}")

    rows = []
    for i, t in enumerate(tests, 1):
        name = t.stem[len("test_"):]
        b, f = run(qb, t, correct=False), run(qb, t, correct=True)
        bad_buggy = b["status"] in ("fails", "timeout")
        valid = bad_buggy and f["status"] == "passes"
        rows.append({"program": name, "buggy": b["status"], "buggy_failed": b["failed"], "buggy_passed": b["passed"],
                     "fixed": f["status"], "fixed_failed": f["failed"], "fixed_passed": f["passed"],
                     "valid_pair": "yes" if valid else "NO"})
        print(f"[{i:2}/{len(tests)}] {name:28} buggy: {b['status']:8} fixed: {f['status']:8} {'' if valid else '<-- check'}")

    with open("quixbugs_check.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    n = len(rows)
    fails = sum(r["buggy"] == "fails" for r in rows)
    timeouts = sum(r["buggy"] == "timeout" for r in rows)
    fixed_ok = sum(r["fixed"] == "passes" for r in rows)
    valid = [r["program"] for r in rows if r["valid_pair"] == "yes"]
    print("\n================ SUMMARY ================")
    print(f"Programs with tests:                         {n}")
    print(f"Buggy version fails its tests:               {fails}")
    print(f"Buggy version loops forever (timeout):       {timeouts}")
    print(f"Fixed version passes all its tests:          {fixed_ok}")
    print(f"Valid pairs (buggy fails, fixed passes):     {len(valid)}")
    others = [r["program"] for r in rows if r["valid_pair"] != "yes"]
    if others:
        print(f"Check these by hand: {', '.join(others)}")
    print("Details saved to quixbugs_check.csv")


if __name__ == "__main__":
    main()