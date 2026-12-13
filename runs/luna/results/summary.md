# Results

Programs: 40. Tests generated: 800. Failing on the buggy version: 425.

## Test outcomes (RQ1)

| Generated from | Passing | Bug-validating | Bug-revealing | Broken |
|---|---|---|---|---|
| code | 194 | 41 | 135 | 30 |
| spec | 139 | 1 | 232 | 28 |

Bugs exposed by at least one failing test (all lost under discard-all): **38 of 40**.
Bugs confirmed by a kept passing test (bug-validating, kept by the pass filter): 10 programs.

## Triage strategies: all (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 38 | – |
| keep_all | 425 | 0.86 | 1.00 | 0.93 | 38 / 38 | 11.18 |
| judge_A_code | 380 | 0.91 | 0.94 | 0.93 | 38 / 38 | 10.00 |
| judge_B_spec | 388 | 0.93 | 0.98 | 0.95 | 38 / 38 | 10.21 |
| judge_C_spec_code | 369 | 0.95 | 0.95 | 0.95 | 38 / 38 | 9.71 |
| judge_B_spec_x5 | 392 | 0.92 | 0.98 | 0.95 | 38 / 38 | 10.32 |

## Triage strategies: gen_code (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 25 | – |
| keep_all | 165 | 0.82 | 1.00 | 0.90 | 25 / 25 | 6.60 |
| judge_A_code | 155 | 0.83 | 0.95 | 0.88 | 25 / 25 | 6.20 |
| judge_B_spec | 133 | 0.98 | 0.97 | 0.98 | 25 / 25 | 5.32 |
| judge_C_spec_code | 136 | 0.90 | 0.91 | 0.91 | 25 / 25 | 5.44 |
| judge_B_spec_x5 | 135 | 0.96 | 0.96 | 0.96 | 25 / 25 | 5.40 |

## Triage strategies: gen_spec (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 37 | – |
| keep_all | 260 | 0.89 | 1.00 | 0.94 | 37 / 37 | 7.03 |
| judge_A_code | 225 | 0.97 | 0.94 | 0.95 | 37 / 37 | 6.08 |
| judge_B_spec | 255 | 0.90 | 0.99 | 0.94 | 37 / 37 | 6.89 |
| judge_C_spec_code | 233 | 0.97 | 0.97 | 0.97 | 37 / 37 | 6.30 |
| judge_B_spec_x5 | 257 | 0.90 | 1.00 | 0.94 | 37 / 37 | 6.95 |

Judge B x5: unanimous votes on 411 of 425 failing tests.
