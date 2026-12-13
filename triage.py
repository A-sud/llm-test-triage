#!/usr/bin/env python3
"""
Spec-grounded triage of failing LLM-generated unit tests -- experiment pipeline.

Steps (run in order):
  python triage.py prepare  --quixbugs PATH   split each QuixBugs program into code / spec, build run folders
  python triage.py generate                   LLM writes tests (from code, and from spec + signature)
  python triage.py run                        run every test on the buggy and the fixed version, label it
  python triage.py judge                      LLM judges A / B / C / B x5 review every failing test
  python triage.py score                      precision, recall, bugs recovered, review effort -> results/

Settings come from environment variables (see README.md):
  LLM_API_KEY, LLM_MODEL, LLM_BASE_URL (optional), MOCK=1 (no LLM, for a dry run)
"""
import argparse, ast, concurrent.futures as cf, csv, hashlib, json, os, random, re, shutil, subprocess, sys, textwrap, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# settings.env (KEY=VALUE per line) fills in any setting not already set in the environment
_env_file = ROOT / "settings.env"
if _env_file.exists():
    for _line in _env_file.read_text(encoding="utf-8").splitlines():
        if "=" in _line and not _line.strip().startswith("#"):
            _k, _v = _line.split("=", 1)
            if _v.strip():
                os.environ.setdefault(_k.strip(), _v.strip())

RUN = os.environ.get("RUN", "main")                 # name of this experiment run (e.g. one per model)
DATA = ROOT / "runs" / RUN / "data"
RESULTS = ROOT / "runs" / RUN / "results"
CACHE = ROOT / "llm_cache"                          # shared by all runs; keyed by model + prompt
WORK = DATA / "workdirs"            # buggy/ and fixed/ copies of the programs, ready to import
ONLY = [x.strip() for x in os.environ.get("ONLY", "").split(",") if x.strip()]   # pilot: limit to these programs

N_TESTS = int(os.environ.get("N_TESTS", "10"))      # tests requested per program per condition
TIMEOUT = float(os.environ.get("TEST_TIMEOUT", "5"))  # seconds per test run
WORKERS = int(os.environ.get("WORKERS", "6"))       # parallel LLM calls
VOTES = 5                                           # samples for the majority-vote judge
MOCK = os.environ.get("MOCK") == "1"

GEN_CONDITIONS = ["code", "spec"]
JUDGES = ["A_code", "B_spec", "C_spec_code"]
STRATEGIES = ["discard_all", "keep_all", "judge_A_code", "judge_B_spec", "judge_C_spec_code", "judge_B_spec_x5"]


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def save(name, obj):
    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / name).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")


# --------------------------------------------------------------------------- prepare
def split_program(src, stem):
    """Return (code_only, spec, signature, func_name) for one QuixBugs program."""
    tree = ast.parse(src)
    lines = src.splitlines()
    drop, spec_parts = set(), []

    def is_str(node):
        return isinstance(node, ast.Expr) and isinstance(getattr(node, "value", None), ast.Constant) and isinstance(node.value.value, str)

    for node in tree.body:                                   # module-level strings (QuixBugs puts the spec after the function)
        if is_str(node):
            spec_parts.append(node.value.value)
            drop.update(range(node.lineno, node.end_lineno + 1))
    funcs = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    for f in ast.walk(tree):                                 # docstrings inside functions
        if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and f.body and is_str(f.body[0]):
            spec_parts.append(f.body[0].value.value)
            drop.update(range(f.body[0].lineno, f.body[0].end_lineno + 1))
    main = next((f for f in funcs if f.name == stem), funcs[0] if funcs else None)
    if main is None:
        raise ValueError("no function found")
    code_only = "\n".join(l for i, l in enumerate(lines, 1) if i not in drop)
    code_only = re.sub(r"\n{3,}", "\n\n", code_only).strip() + "\n"
    sig = lines[main.lineno - 1].strip()
    spec = "\n\n".join(textwrap.dedent(s).strip() for s in spec_parts).strip()
    return code_only, spec, sig, main.name


def make_workdir(src_dir, dest, node_src):
    """Copy one version (buggy or fixed) of all programs so tests can `from name import name`."""
    if dest.exists():
        shutil.rmtree(dest)
    dest.mkdir(parents=True)
    for p in src_dir.glob("*.py"):
        text = p.read_text(encoding="utf-8", errors="replace")
        text = re.sub(r"^(\s*)from\s+\.(\w+)\s+import", r"\1from \2 import", text, flags=re.M)  # relative -> absolute
        (dest / p.name).write_text(text, encoding="utf-8")
    if node_src and not (dest / "node.py").exists():
        (dest / "node.py").write_text(node_src, encoding="utf-8")


def cmd_prepare(args):
    qb = Path(args.quixbugs).expanduser().resolve()
    buggy_dir, fixed_dir = qb / "python_programs", qb / "correct_python_programs"
    if not buggy_dir.is_dir() or not fixed_dir.is_dir():
        sys.exit(f"Not a QuixBugs folder (need python_programs/ and correct_python_programs/): {qb}")
    node_file = next((p for p in [buggy_dir / "node.py", fixed_dir / "node.py", *qb.rglob("node.py")] if p.exists()), None)
    node_src = node_file.read_text(encoding="utf-8") if node_file else ""

    programs, skipped = [], []
    for p in sorted(buggy_dir.glob("*.py")):
        stem = p.stem
        if stem in ("node", "__init__") or stem.endswith("_test"):
            continue
        if ONLY and stem not in ONLY:
            continue
        fixed = fixed_dir / p.name
        if not fixed.exists():
            skipped.append((stem, "no corrected version"))
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        try:
            code_only, spec, sig, func = split_program(src, stem)
        except Exception as e:
            skipped.append((stem, f"parse error: {e}"))
            continue
        uses_node = bool(re.search(r"\bNode\b|\.successors?\b|\.predecessors|\.incoming_nodes|\.outgoing_nodes", src))
        programs.append({"name": stem, "func": func, "signature": sig, "spec": spec, "code_only": code_only,
                         "uses_node": uses_node, "spec_missing": not spec})
    make_workdir(buggy_dir, WORK / "buggy", node_src)
    make_workdir(fixed_dir, WORK / "fixed", node_src)
    save("programs.json", {"node_src": node_src, "programs": programs})
    print(f"Run '{RUN}': prepared {len(programs)} programs  ({sum(p['uses_node'] for p in programs)} use graph/Node inputs)")
    for p in programs:
        if p["spec_missing"]:
            print(f"  WARNING {p['name']}: no docstring found, spec is empty")
    for s, why in skipped:
        print(f"  skipped {s}: {why}")


# --------------------------------------------------------------------------- LLM
_client = None


def llm(messages, temperature=0.0, tag="", sample=0):
    """One chat call, cached on disk so a rerun never pays twice."""
    model = os.environ.get("LLM_MODEL", "mock" if MOCK else "")
    key = hashlib.sha256(json.dumps([model, messages, temperature, sample]).encode()).hexdigest()
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{key}.json"
    if f.exists():
        try:
            return json.loads(f.read_text(encoding="utf-8"))["text"]
        except Exception:                                    # half-written file from an earlier crash: ask again
            f.unlink(missing_ok=True)
    if MOCK:
        text = mock_llm(messages, tag, sample)
    else:
        global _client
        if _client is None:
            try:
                from openai import OpenAI
            except ImportError:
                sys.exit("Install the client first:  pip install openai")
            if not model or not os.environ.get("LLM_API_KEY"):
                sys.exit("Set LLM_API_KEY and LLM_MODEL (and LLM_BASE_URL if not OpenAI). See README.md")
            _client = OpenAI(api_key=os.environ["LLM_API_KEY"], base_url=os.environ.get("LLM_BASE_URL") or None)
        for attempt in range(6):
            try:
                try:
                    r = _client.chat.completions.create(model=model, messages=messages, temperature=temperature)
                except Exception as e:                       # some reasoning models accept only their default temperature
                    if "temperature" not in str(e).lower():
                        raise
                    r = _client.chat.completions.create(model=model, messages=messages)
                text = r.choices[0].message.content or ""
                break
            except Exception as e:                           # rate limits, timeouts: back off and retry
                if attempt == 5:
                    raise
                wait = 2 ** attempt + random.random()
                print(f"  LLM error ({type(e).__name__}), retrying in {wait:.0f}s")
                time.sleep(wait)
    tmp = f.with_suffix(f".{os.getpid()}.{random.randint(0, 1 << 30)}.tmp")
    tmp.write_text(json.dumps({"tag": tag, "messages": messages, "text": text}, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, f)                                       # a crash can no longer leave a half-written cache file
    return text


def mock_llm(messages, tag, sample):
    """Offline stand-in used with MOCK=1, only to check that the pipeline runs."""
    prompt = messages[-1]["content"]
    if tag.startswith("gen"):
        func = re.search(r"from \w+ import (\w+)", prompt).group(1)
        exs = re.findall(r">>> (\w+\(.*?\))\s*\n\s*(\S.*)", prompt)
        tests = [f"from {func} import {func}", ""]
        for i, (call, exp) in enumerate(exs[:3], 1):
            tests += [f"def test_{2*i-1}():", f"    assert {call} == {exp}", "",
                      f"def test_{2*i}():", f"    assert {call} == {exp} + 1", ""]
        return "```python\n" + "\n".join(tests) + "\n```"
    if tag == "judge_A_code":
        return "VERDICT: DISCARD\nThe implementation disagrees with the test."
    test = prompt.split("Failing test:")[-1]
    ok = not re.search(r"\+ 1\s*$", test.strip().strip("`").strip(), flags=re.M)
    return f"VERDICT: {'KEEP' if ok else 'DISCARD'}\nMock reasoning."


def extract_code(text):
    m = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S)
    return max(m, key=len) if m else text


# --------------------------------------------------------------------------- generate
GEN_SYSTEM = "You are an expert Python developer who writes precise pytest unit tests."


def gen_prompt(p, cond, node_src):
    rules = textwrap.dedent(f"""
        Requirements:
        - Start the file with: from {p['name']} import {p['func']}""")
    if p["uses_node"]:
        rules += "\n- Also import the Node class with: from node import Node"
    rules += textwrap.dedent(f"""
        - Write exactly {N_TESTS} test functions named test_1 ... test_{N_TESTS}.
        - Each test contains exactly one assert that compares a call of {p['func']} with its expected result.
        - Cover normal cases and edge cases. Do not use randomness, files or the network.
        - Return only one ```python code block.""")
    node = f"\n\nThe Node class used for graph inputs:\n```python\n{node_src}\n```" if p["uses_node"] and node_src else ""
    if cond == "code":
        body = f"Write {N_TESTS} pytest unit tests for this Python function.\n\nImplementation:\n```python\n{p['code_only']}```{node}\n{rules}"
    else:
        body = (f"Write {N_TESTS} pytest unit tests for a Python function. You are given its signature and "
                f"specification, not its implementation.\n\nSignature:\n{p['signature']}\n\nSpecification:\n{p['spec']}{node}\n{rules}")
    return [{"role": "system", "content": GEN_SYSTEM}, {"role": "user", "content": body}]


def split_tests(code, p):
    """Turn one generated test file into standalone test scripts, one per test function."""
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return []
    lines = code.splitlines()
    seg = lambda n: "\n".join(lines[n.lineno - 1 - len(getattr(n, "decorator_list", []) or []): n.end_lineno])
    header = [seg(n) for n in tree.body if not (isinstance(n, ast.FunctionDef) and n.name.startswith("test"))
              and isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign))]
    header = [h for h in header if "import pytest" not in h]
    tests = []
    for n in tree.body:
        if isinstance(n, ast.FunctionDef) and n.name.startswith("test"):
            src = "\n\n".join(header + [seg(n)])
            tests.append({"test_name": n.name, "source": src})
    return tests


def cmd_generate(args):
    progs = load("programs.json")
    jobs = [(p, c) for p in progs["programs"] for c in GEN_CONDITIONS]
    out = []

    def work(job):
        p, cond = job
        text = llm(gen_prompt(p, cond, progs["node_src"]), temperature=0.0, tag=f"gen_{cond}")
        tests = split_tests(extract_code(text), p)
        return [{"program": p["name"], "gen": cond, "test_id": f"{p['name']}:{cond}:{t['test_name']}", **t} for t in tests], (p["name"], cond, len(tests))

    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for i, (tests, (name, cond, n)) in enumerate(ex.map(work, jobs), 1):
            out += tests
            print(f"[{i}/{len(jobs)}] {name} ({cond}): {n} tests" + ("   <-- none parsed" if n == 0 else ""))
    save("tests.json", out)
    print(f"Saved {len(out)} tests to data/tests.json")


# --------------------------------------------------------------------------- run
def run_one(source, version):
    """Run a single test script against the buggy or fixed version. Returns pass / fail / error / timeout."""
    tmp = DATA / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    f = tmp / f"t_{hashlib.md5((source + version).encode()).hexdigest()}.py"
    name = re.findall(r"^def (test\w*)\(", source, flags=re.M)[-1]
    f.write_text("import sys\nsys.setrecursionlimit(5000)\n" + source + f"\n\nif __name__ == '__main__':\n    {name}()\n", encoding="utf-8")
    env = {**os.environ, "PYTHONPATH": str(WORK / version), "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"}
    try:
        r = subprocess.run([sys.executable, str(f)], cwd=str(tmp), env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        f.unlink(missing_ok=True)
        return "timeout", ""
    f.unlink(missing_ok=True)
    if r.returncode == 0:
        return "pass", ""
    err = (r.stderr.strip().splitlines() or [""])[-1][:300]
    return ("fail" if err.startswith("AssertionError") else "error"), err


def label(buggy, fixed):
    b, x = buggy == "pass", fixed == "pass"
    if not b and x:
        return "bug_revealing"
    if not b and not x:
        return "broken"
    if b and not x:
        return "bug_validating"
    return "passing"


def cmd_run(args):
    tests = load("tests.json")

    def work(t):
        b, berr = run_one(t["source"], "buggy")
        x, xerr = run_one(t["source"], "fixed")
        return {**t, "buggy": b, "buggy_err": berr, "fixed": x, "fixed_err": xerr, "label": label(b, x)}

    rows = []
    with cf.ThreadPoolExecutor(max(2, os.cpu_count() or 2)) as ex:
        for i, r in enumerate(ex.map(work, tests), 1):
            rows.append(r)
            if i % 50 == 0 or i == len(tests):
                print(f"ran {i}/{len(tests)} tests")
    shutil.rmtree(DATA / "tmp", ignore_errors=True)
    save("runs.json", rows)
    counts = {}
    for r in rows:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    print("Labels:", counts)


# --------------------------------------------------------------------------- judge
JUDGE_SYSTEM = ("You review unit tests that FAILED when run against a Python function. For each, decide whether the "
                "test's expectation is correct (so the function has a bug and the test should be kept and reported) "
                "or whether the test itself is wrong (wrong expected value, invalid input, or broken test code).")
JUDGE_ASK = ("Answer with exactly 'VERDICT: KEEP' (the test is correct; the function is buggy) or "
             "'VERDICT: DISCARD' (the test is wrong) on the first line, then one sentence of reasoning.")


def judge_prompt(judge, p, test, node_src):
    node = f"\n\nThe Node class used for graph inputs:\n```python\n{node_src}\n```" if p["uses_node"] and node_src else ""
    spec = f"Signature:\n{p['signature']}\n\nSpecification:\n{p['spec']}"
    code = f"Implementation:\n```python\n{p['code_only']}```"
    ctx = {"A_code": code, "B_spec": spec, "C_spec_code": spec + "\n\n" + code}[judge]
    return [{"role": "system", "content": JUDGE_SYSTEM},
            {"role": "user", "content": f"{ctx}{node}\n\nFailing test:\n```python\n{test}\n```\n\n{JUDGE_ASK}"}]


def verdict(text):
    m = re.search(r"VERDICT:\s*\**\s*(KEEP|DISCARD)", text, flags=re.I)
    return (m.group(1).upper() if m else "DISCARD"), bool(m)


def cmd_judge(args):
    progs = {p["name"]: p for p in load("programs.json")["programs"]}
    node_src = load("programs.json")["node_src"]
    failing = [r for r in load("runs.json") if r["buggy"] != "pass"]
    print(f"{len(failing)} failing tests to judge ({len(failing) * (len(JUDGES) + VOTES)} LLM calls, cached)")
    jobs = [(i, j, s) for i in range(len(failing)) for j, s in
            [(j, 0) for j in JUDGES] + [("B_spec_x5", s) for s in range(VOTES)]]

    def work(job):
        i, j, s = job
        r, p = failing[i], progs[failing[i]["program"]]
        base = "B_spec" if j == "B_spec_x5" else j
        temp = 0.7 if j == "B_spec_x5" else 0.0
        text = llm(judge_prompt(base, p, r["source"], node_src), temperature=temp, tag=f"judge_{base}", sample=s)
        return i, j, s, text

    out = {i: {} for i in range(len(failing))}
    with cf.ThreadPoolExecutor(WORKERS) as ex:
        for n, (i, j, s, text) in enumerate(ex.map(work, jobs), 1):
            v, ok = verdict(text)
            out[i].setdefault(j, []).append({"verdict": v, "parsed": ok, "reason": text.strip()[:400]})
            if n % 50 == 0 or n == len(jobs):
                print(f"judged {n}/{len(jobs)}")
    rows = []
    for i, r in enumerate(failing):
        row = {k: r[k] for k in ("test_id", "program", "gen", "label", "buggy", "fixed", "buggy_err", "source")}
        for j in JUDGES:
            row[f"judge_{j}"] = out[i][j][0]["verdict"]
            row[f"reason_{j}"] = out[i][j][0]["reason"]
        votes = [v["verdict"] for v in out[i]["B_spec_x5"]]
        row["judge_B_spec_x5"] = "KEEP" if votes.count("KEEP") > len(votes) / 2 else "DISCARD"
        row["votes_B_spec_x5"] = f"{votes.count('KEEP')}/{len(votes)} KEEP"
        row["unparsed"] = sum(not v["parsed"] for vs in out[i].values() for v in vs)
        rows.append(row)
    save("judgements.json", rows)
    print(f"Saved data/judgements.json  (unparsed answers: {sum(r['unparsed'] for r in rows)})")


# --------------------------------------------------------------------------- score
def decisions(row, strat):
    if strat == "discard_all":
        return False
    if strat == "keep_all":
        return True
    return row[strat] == "KEEP"


def score_block(rows, runs, label):
    out = []
    br_programs = {r["program"] for r in rows if r["label"] == "bug_revealing"}
    for s in STRATEGIES:
        tp = sum(1 for r in rows if decisions(r, s) and r["label"] == "bug_revealing")
        fp = sum(1 for r in rows if decisions(r, s) and r["label"] != "bug_revealing")
        fn = sum(1 for r in rows if not decisions(r, s) and r["label"] == "bug_revealing")
        tn = sum(1 for r in rows if not decisions(r, s) and r["label"] != "bug_revealing")
        kept = tp + fp
        prec = tp / kept if kept else None
        rec = tp / (tp + fn) if (tp + fn) else None
        f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if prec is not None and rec is not None else None)
        bugs = len({r["program"] for r in rows if decisions(r, s) and r["label"] == "bug_revealing"})
        effort = kept / bugs if bugs else None
        out.append({"subset": label, "strategy": s, "failing_tests": len(rows), "kept": kept, "TP": tp, "FP": fp, "FN": fn, "TN": tn,
                    "precision": prec, "recall": rec, "F1": f1, "bugs_recovered": bugs,
                    "bugs_recoverable": len(br_programs), "review_effort_tests_per_bug": effort})
    return out


def fmt(v):
    return "–" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v))


def cmd_score(args):
    runs, rows = load("runs.json"), load("judgements.json")
    n_prog = len(load("programs.json")["programs"])
    table = score_block(rows, runs, "all")
    for g in GEN_CONDITIONS:
        table += score_block([r for r in rows if r["gen"] == g], [r for r in runs if r["gen"] == g], f"gen_{g}")
    RESULTS.mkdir(parents=True, exist_ok=True)
    with open(RESULTS / "scores.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(table[0]))
        w.writeheader()
        w.writerows(table)
    with open(RESULTS / "judgements.csv", "w", newline="", encoding="utf-8-sig") as f:
        keys = [k for k in rows[0] if k != "source"] + ["source"]
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    labels = {}
    for r in runs:
        labels.setdefault(r["gen"], {}).setdefault(r["label"], 0)
        labels[r["gen"]][r["label"]] += 1
    md = ["# Results", "", f"Programs: {n_prog}. Tests generated: {len(runs)}. Failing on the buggy version: {len(rows)}.", "",
          "## Test outcomes (RQ1)", "", "| Generated from | Passing | Bug-validating | Bug-revealing | Broken |", "|---|---|---|---|---|"]
    for g in GEN_CONDITIONS:
        c = labels.get(g, {})
        md.append(f"| {g} | {c.get('passing', 0)} | {c.get('bug_validating', 0)} | {c.get('bug_revealing', 0)} | {c.get('broken', 0)} |")
    lost = len({r['program'] for r in rows if r['label'] == 'bug_revealing'})
    md += ["", f"Bugs exposed by at least one failing test (all lost under discard-all): **{lost} of {n_prog}**.",
           f"Bugs confirmed by a kept passing test (bug-validating, kept by the pass filter): "
           f"{len({r['program'] for r in runs if r['label'] == 'bug_validating'})} programs.", ""]
    for subset in ["all"] + [f"gen_{g}" for g in GEN_CONDITIONS]:
        md += [f"## Triage strategies: {subset} (RQ2, RQ3)", "",
               "| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |", "|---|---|---|---|---|---|---|"]
        for t in table:
            if t["subset"] == subset:
                md.append(f"| {t['strategy']} | {t['kept']} | {fmt(t['precision'])} | {fmt(t['recall'])} | {fmt(t['F1'])} | "
                          f"{t['bugs_recovered']} / {t['bugs_recoverable']} | {fmt(t['review_effort_tests_per_bug'])} |")
        md.append("")
    agree = [r for r in rows]
    if agree:
        unan = sum(1 for r in agree if r["votes_B_spec_x5"] in (f"0/{VOTES} KEEP", f"{VOTES}/{VOTES} KEEP"))
        md += [f"Judge B x5: unanimous votes on {unan} of {len(agree)} failing tests.", ""]
    (RESULTS / "summary.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"\nWrote runs/{RUN}/results/summary.md, scores.csv and judgements.csv")


# --------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--quixbugs", required=True, help="path to the cloned QuixBugs folder")
    for c in ("generate", "run", "judge", "score"):
        sub.add_parser(c)
    a = ap.parse_args()
    {"prepare": cmd_prepare, "generate": cmd_generate, "run": cmd_run, "judge": cmd_judge, "score": cmd_score}[a.cmd](a)


if __name__ == "__main__":
    main()