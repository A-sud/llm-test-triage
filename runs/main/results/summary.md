# Results

Programs: 40. Tests generated: 800. Failing on the buggy version: 328.

## Test outcomes (RQ1)

| Generated from | Passing | Bug-validating | Bug-revealing | Broken |
|---|---|---|---|---|
| code | 199 | 124 | 64 | 13 |
| spec | 149 | 0 | 220 | 31 |

Bugs exposed by at least one failing test (all lost under discard-all): **38 of 40**.
Bugs confirmed by a kept passing test (bug-validating, kept by the pass filter): 25 programs.

## Triage strategies: all (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 38 | – |
| keep_all | 328 | 0.87 | 1.00 | 0.93 | 38 / 38 | 8.63 |
| judge_A_code | 289 | 0.98 | 0.99 | 0.98 | 38 / 38 | 7.61 |
| judge_B_spec | 297 | 0.93 | 0.97 | 0.95 | 38 / 38 | 7.82 |
| judge_C_spec_code | 297 | 0.93 | 0.97 | 0.95 | 38 / 38 | 7.82 |
| judge_B_spec_x5 | 296 | 0.93 | 0.97 | 0.95 | 38 / 38 | 7.79 |

## Triage strategies: gen_code (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 12 | – |
| keep_all | 77 | 0.83 | 1.00 | 0.91 | 12 / 12 | 6.42 |
| judge_A_code | 64 | 1.00 | 1.00 | 1.00 | 12 / 12 | 5.33 |
| judge_B_spec | 58 | 1.00 | 0.91 | 0.95 | 12 / 12 | 4.83 |
| judge_C_spec_code | 57 | 0.98 | 0.88 | 0.93 | 12 / 12 | 4.75 |
| judge_B_spec_x5 | 58 | 1.00 | 0.91 | 0.95 | 12 / 12 | 4.83 |

## Triage strategies: gen_spec (RQ2, RQ3)

| Strategy | Kept | Precision | Recall | F1 | Bugs recovered | Tests reviewed per bug |
|---|---|---|---|---|---|---|
| discard_all | 0 | – | 0.00 | – | 0 / 37 | – |
| keep_all | 251 | 0.88 | 1.00 | 0.93 | 37 / 37 | 6.78 |
| judge_A_code | 225 | 0.97 | 0.99 | 0.98 | 37 / 37 | 6.08 |
| judge_B_spec | 239 | 0.91 | 0.99 | 0.95 | 37 / 37 | 6.46 |
| judge_C_spec_code | 240 | 0.91 | 1.00 | 0.95 | 37 / 37 | 6.49 |
| judge_B_spec_x5 | 238 | 0.92 | 0.99 | 0.95 | 37 / 37 | 6.43 |

Judge B x5: unanimous votes on 325 of 328 failing tests.
