# Results

Programs: 5. Tests generated: 100. Failing on the buggy version: 50.

## Test outcomes (RQ1)

| Generated from | Passing | Bug-validating | Bug-revealing | Broken |
|---|---|---|---|---|
| code | 23 | 9 | 8 | 10 |
| spec | 18 | 0 | 32 | 0 |

Bugs exposed by at least one failing test (all lost under discard-all): **5 of 5**.
Bugs confirmed by a kept passing test (bug-validating, kept by the pass filter): 2 programs.

## Triage strategies: all (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 5 | – |
| keep_all | 50 | 0.80 | 1.00 | 0.89 | 5 / 5 | 10.00 |
| judge_A_code | 40 | 1.00 | 1.00 | 1.00 | 5 / 5 | 8.00 |
| judge_B_spec | 39 | 1.00 | 0.97 | 0.99 | 5 / 5 | 7.80 |
| judge_C_spec_code | 40 | 0.97 | 0.97 | 0.97 | 5 / 5 | 8.00 |
| judge_B_spec_x5 | 39 | 1.00 | 0.97 | 0.99 | 5 / 5 | 7.80 |

## Triage strategies: gen_code (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 1 | – |
| keep_all | 18 | 0.44 | 1.00 | 0.62 | 1 / 1 | 18.00 |
| judge_A_code | 8 | 1.00 | 1.00 | 1.00 | 1 / 1 | 8.00 |
| judge_B_spec | 7 | 1.00 | 0.88 | 0.93 | 1 / 1 | 7.00 |
| judge_C_spec_code | 8 | 0.88 | 0.88 | 0.88 | 1 / 1 | 8.00 |
| judge_B_spec_x5 | 7 | 1.00 | 0.88 | 0.93 | 1 / 1 | 7.00 |

## Triage strategies: gen_spec (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 5 | – |
| keep_all | 32 | 1.00 | 1.00 | 1.00 | 5 / 5 | 6.40 |
| judge_A_code | 32 | 1.00 | 1.00 | 1.00 | 5 / 5 | 6.40 |
| judge_B_spec | 32 | 1.00 | 1.00 | 1.00 | 5 / 5 | 6.40 |
| judge_C_spec_code | 32 | 1.00 | 1.00 | 1.00 | 5 / 5 | 6.40 |
| judge_B_spec_x5 | 32 | 1.00 | 1.00 | 1.00 | 5 / 5 | 6.40 |

Judge B x5: unanimous votes on 50 of 50 failing tests.
