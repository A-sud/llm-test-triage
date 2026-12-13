# QuixBugs triage experiment: step-by-step guide

This folder runs the whole experiment for the paper *Don't Discard the Red: Specification-Grounded Triage of Failing LLM-Generated Unit Tests*.

One script, `triage.py`, does five steps in order:

| Step | Command | What it does | Output |
|---|---|---|---|
| 1 | `prepare` | Splits each QuixBugs program into **code** (docstring removed) and **spec** (docstring + signature) | `runs/main/data/programs.json` |
| 2 | `generate` | The LLM writes 10 tests per program, once from the code and once from the spec | `runs/main/data/tests.json` |
| 3 | `run` | Runs every test on the buggy and on the fixed version and labels it | `runs/main/data/runs.json` |
| 4 | `judge` | Judges A (code), B (spec only), C (spec + code) and B×5 review every failing test | `runs/main/data/judgements.json` |
| 5 | `score` | Precision, recall, F1, bugs recovered, review effort | `runs/main/results/` |

Every LLM answer is saved in `llm_cache/`, so if a step stops halfway, running it again continues without paying twice.

---

## Step 0: Install (10 minutes)

You need **Python 3.9 or newer** and **git**.

Open a terminal (on Windows: PowerShell) in this folder and run:

```bash
python -m venv .venv
# Windows:      .venv\Scripts\activate
# macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
pip install pytest pytest-timeout
```

Then download QuixBugs **next to** this folder:

```bash
cd ..
git clone https://github.com/jkoppel/QuixBugs
cd quixtriage
```

Your folders should now look like this:

```
some-folder/
├── QuixBugs/        (python_programs/, correct_python_programs/, python_testcases/, ...)
└── quixtriage/      (triage.py, settings.env, README.md)
```

---

## Step 1: Sanity-check QuixBugs (5 minutes)

Confirm that QuixBugs' own tests fail on the buggy versions and pass on the fixed ones:

```bash
cd ../QuixBugs
pytest --timeout=5 python_testcases -q              # buggy versions: expect many failures
pytest --timeout=5 --correct python_testcases -q    # fixed versions: expect (almost) all to pass
cd ../quixtriage
```

Write down the two summary lines (e.g. "xx failed, yy passed"). This goes in your paper's Dataset section as a validity check. If a program's fixed version also fails its own tests, note its name and mention it in the paper.

---

## Step 2: Choose an LLM and fill in `settings.env` (5 minutes)

Open `settings.env` in any text editor and fill in:

```
LLM_API_KEY=your-key-here
LLM_MODEL=gpt-4o-mini
LLM_BASE_URL=
```

- **OpenAI:** leave `LLM_BASE_URL` empty. A small model such as `gpt-4o-mini` is cheap and fast enough for the main run.
- **Another provider** (DeepSeek, Groq, Google Gemini, OpenRouter, or a local model with Ollama): most offer an "OpenAI-compatible" endpoint. Put that URL in `LLM_BASE_URL` and the provider's model name in `LLM_MODEL`. Copy the exact URL from the provider's documentation. For Ollama on your own computer it is normally `http://localhost:11434/v1` with any text as the key.

Never share `settings.env` or put it in your paper's appendix: it contains your key.

---

## Step 3: Dry run without an LLM (2 minutes)

This checks that everything is installed correctly, without spending anything. In `settings.env` set `MOCK=1` and `RUN=dryrun`, then:

```bash
python triage.py prepare --quixbugs ../QuixBugs
python triage.py generate
python triage.py run
python triage.py judge
python triage.py score
```

`prepare` should print `prepared 40 programs` (or close to it) and say how many use graph/Node inputs. The other steps should finish without errors.

**The dry-run results are meaningless.** The mock LLM only writes tests for programs that have examples in their docstring, and its "judges" are fake. When it works, set `MOCK=` (empty) and `RUN=pilot` again.

---

## Step 4: Pilot on 5 programs (15 minutes)

In `settings.env`:

```
MOCK=
RUN=pilot
ONLY=bitcount,gcd,quicksort,sieve,flatten
```

Run the five commands again (same as Step 3). Then **look at the files by hand**:

1. `runs/pilot/data/tests.json`: do the generated tests look sensible? Is each one a single `assert`?
2. `runs/pilot/data/runs.json`: check `buggy` / `fixed` / `label` for a few tests. For `bitcount`, the buggy version should show `timeout`.
3. `runs/pilot/results/judgements.csv`: open in Excel. Read a few `reason_...` columns to see why each judge decided what it did.

If something looks wrong (e.g. no tests parsed for a program), check the LLM's raw answer in `llm_cache/` (each file is one call; `tag` says which step).

---

## Step 5: Full run on all 40 programs (1–2 hours)

In `settings.env`:

```
RUN=main
ONLY=
```

Then:

```bash
python triage.py prepare --quixbugs ../QuixBugs
python triage.py generate     # 80 LLM calls
python triage.py run          # about 1,600 test executions
python triage.py judge        # 8 LLM calls per failing test
python triage.py score
```

If you hit rate limits, lower `WORKERS` in `settings.env` (e.g. to 2) and run the same command again; it continues from the cache.

**Optional second model** (makes the paper stronger if time allows): set `RUN=model2` and a different `LLM_MODEL`, and run the five commands again. Results go to `runs/model2/`, separately.

---

## Step 6: Read the results

Open `runs/main/results/summary.md`. It already contains the tables for your Results section:

| What you see | Which research question |
|---|---|
| **Test outcomes** table: passing / bug-validating / bug-revealing / broken per generation condition | **RQ1**: how many real bugs the pass filter throws away |
| "Bugs exposed by at least one failing test: X of 40" | **RQ1**: the bugs that discard-all loses |
| **Triage strategies** tables: precision, recall, F1, bugs recovered | **RQ2**: which judge separates bug-revealing from broken tests best, and whether hiding the code (B) beats showing it (A) |
| "Tests reviewed per bug" column | **RQ3**: review effort for the developer |
| "Judge B x5: unanimous votes on N of M" | Stability of the judge |

`scores.csv` has the same numbers for charts. `judgements.csv` has every failing test with each judge's verdict and reason, which you use for the qualitative analysis.

### Qualitative analysis (for the Discussion section)

In `judgements.csv`, filter for rows where **Judge A says DISCARD but Judge B says KEEP and the label is `bug_revealing`**. These are tests where seeing the code misled the judge. Pick 2–3 clear ones and quote them in the paper as examples. Do the same for the opposite case (B wrong, A right) so the discussion is balanced.

---

## How the labels work

| Buggy version | Fixed version | Label | Goes to the judges? |
|---|---|---|---|
| fails (or times out) | passes | `bug_revealing` | yes |
| fails | fails | `broken` | yes |
| passes | fails | `bug_validating` (the test approves the bug) | no |
| passes | passes | `passing` | no |

A test that crashes with an error (e.g. a wrong import) counts as failing.

## What each judge sees

| Judge | Spec (docstring + signature) | Code (docstring removed) | The failing test |
|---|---|---|---|
| A_code | – | yes | yes |
| B_spec (your proposal) | yes | – | yes |
| C_spec_code | yes | yes | yes |
| B_spec_x5 | as B, asked 5 times at temperature 0.7, majority vote | | |

No judge ever sees the fixed version, the test's error message or the test result on the fixed version. For graph programs, every prompt also includes the `Node` class so tests can build graphs.

## Settings you can change (`settings.env`)

| Setting | Default | Meaning |
|---|---|---|
| `RUN` | `main` | Name of the run; results go to `runs/<RUN>/` |
| `ONLY` | empty | Only these programs (pilot) |
| `N_TESTS` | 10 | Tests per program per condition |
| `TEST_TIMEOUT` | 5 | Seconds before a test is stopped |
| `WORKERS` | 6 | Parallel LLM calls |
| `MOCK` | empty | `1` = dry run without an LLM |

## Safety note

The tests are code written by an LLM, and this script runs them on your computer. They are small asserts on QuixBugs functions, but keep the run inside this virtual environment and don't run it as an administrator.
