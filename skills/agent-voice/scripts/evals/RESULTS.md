# By-file split results

Output of `scripts/evals/run.py --scores FILE` on the stored by-file split (`split.json`), from one model pass at the shipped threshold. Model scores vary a little between runs.

```
809 sentences: 125 violations (15.5%); phrase pass reaches 86% of them (5 ms)
split: by source file, seed 20240611, from evals/split.json

train: 402 rows from 63 files, 57 violations
  method                               F1   prec    rec   tp  fp  fn
  phrase pass alone                 0.653  0.527  0.860   49  44   8
  pattern precision >= 0.5          0.760  0.719  0.807   46  18  11
  model at 0.5                      0.695  0.672  0.719   41  20  16
  blend, not shipped                0.824  0.790  0.860   49  13   8

test: 407 rows from 65 files, 68 violations
  method                               F1   prec    rec   tp  fp  fn
  phrase pass alone                 0.638  0.504  0.868   59  58   9
  pattern precision >= 0.5          0.667  0.688  0.647   44  20  24
  model at 0.5                      0.616  0.577  0.662   45  33  23
  blend, not shipped                0.681  0.645  0.721   49  27  19

blend (not shipped): 0.4 x model score + 0.6 x smoothed train pattern precision (unseen pattern = train candidate base rate 0.53); flag at >= 0.50; weight and threshold fit on train F1

ranking over phrase-pass candidates, average precision (old key: model score x hand-set prior; new key: 0.5 x model score + 0.5 x smoothed train precision):
  split  candidates  old AP  new AP  model-only AP
  train          93   0.855   0.926          0.848
  test          117   0.741   0.717          0.672

decision rule, test F1:
  rule                                 F1   prec    rec
  old: model at 0.5                 0.616  0.577  0.662
  new: model at 0.5 (shipped)       0.616  0.577  0.662
  blend (rejected by fixtures)      0.681  0.645  0.721
voicecheck's embedded priors and ranking weight match the ones computed from this split

per pattern, all rows the phrase pass selected, model at 0.5:
  pattern                       hits  viol  trainP  prior  model tp  model fp
  rather than                      7     1    0.00   0.26         1         4
  instead of                       7     0    0.00   0.21         0         3
  not X but Y                      0     0       -   0.53         0         0
  X, not Y                        23     8    0.20   0.25         7        11
  bold fragment                    3     0    0.00   0.26         0         2
  emphasis lead-in                 0     0       -   0.53         0         0
  gets no X at all                 0     0       -   0.53         0         0
  nothing but                      0     0       -   0.53         0         0
  minimizer                        4     3    1.00   0.76         3         1
  carry                            5     4    0.80   0.72         3         0
  name verb                       29    11    0.36   0.38         7         6
  component ownership             11     9    0.83   0.76         9         1
  state phrasing                  30    26    0.71   0.69        22         2
  says so                          5     3    0.33   0.41         3         0
  passive voice                   82    54    0.72   0.72        41        16
  abstract verb                    1     1    1.00   0.68         1         0
  data motion                      9     1    0.00   0.35         1         3
  gating word                      4     1    0.00   0.35         1         1
  verdict verb                     0     0       -   0.53         0         0
  ascribed intent                  0     0       -   0.53         0         0
  evidence framing                14     9    0.00   0.35         7         3
  candor grading                   1     1       -   0.53         1         0
  performed doubt                  0     0       -   0.53         0         0
  vibe word                        5     5    1.00   0.76         4         0
  em-dash aside                    2     0    0.00   0.35         0         2
  absolute                         1     1    1.00   0.68         1         0
  document tour                    3     2    0.67   0.61         2         0
  importance opener                0     0       -   0.53         0         0
  mid-dot chain                    3     2    1.00   0.76         1         1
  draft byline                     1     0       -   0.53         0         1

model lift over the pattern-precision rule, test F1: -0.050 (95% paired bootstrap interval -0.147 to +0.053; 2000 resamples of 407 test rows, seed 7)
```

## Ranking and the decision rule

voicecheck ranks findings by `RANK_WEIGHT x model score + (1 - RANK_WEIGHT) x prior`. A pattern's prior is its train precision, pulled toward the train candidate base rate (0.53) by two pseudo-observations; a pattern with no train hits gets the base rate. `scripts/evals/priors.py --scores FILE --write` regenerates the priors and the weight inside `scripts/voicecheck`. It picks the weight with the best train average precision, computing each candidate's prior from the other train files.

On the test split the new ranking key scores lower than the old one: average precision 0.717 against 0.741. The old key still beats the model score alone (0.672). The new key scores higher on train (0.855 to 0.926), where its priors were measured. The test gap of 0.024 comes from 117 candidates and 68 violations, and no bootstrap interval was computed for it. On test, measured priors did not rank better than the hand-set ones.

voicecheck still flags on the model score at 0.5. The train-fit blend of model score and smoothed precision (0.4 weight, flag at 0.50) raises test F1 from 0.616 to 0.681. Through the full default path, `voicecheck --selftest` then caught 24 of 26 fixture violations, and 25 of 26 with the step-1 blend (0.5 weight, flag at 0.45). The missed fixtures are contrast sentences ("rather than", "instead of"). The corpus holds almost no contrast violations, so it rates those patterns 0.21 to 0.26. With the model score alone, the selftest catches 26 of 26 and flags 0 of 17 clean sentences through the phrase pass, as a default run.

The candor-grading pattern used `candid\w*`, which also matched "candidate". It now matches candid, candidly, candidness and candor.
