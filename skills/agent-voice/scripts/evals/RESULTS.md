# By-file split results

Output of `./run.py` on the stored by-file split (`split.json`), one model pass at the shipped threshold. Model scores vary a little between runs.

```
809 sentences: 125 violations (15.5%); phrase pass reaches 86% of them (51906 ms)
split: by source file, seed 20240611, from evals/split.json

train: 402 rows from 63 files, 57 violations
  method                               F1   prec    rec   tp  fp  fn
  phrase pass alone                 0.653  0.527  0.860   49  44   8
  pattern precision >= 0.5          0.760  0.719  0.807   46  18  11
  model at 0.5                      0.695  0.672  0.719   41  20  16
  model + pattern precision         0.824  0.790  0.860   49  13   8

test: 407 rows from 65 files, 68 violations
  method                               F1   prec    rec   tp  fp  fn
  phrase pass alone                 0.638  0.504  0.868   59  58   9
  pattern precision >= 0.5          0.667  0.688  0.647   44  20  24
  model at 0.5                      0.616  0.577  0.662   45  33  23
  model + pattern precision         0.703  0.662  0.750   51  26  17

blend: 0.5 x model score + 0.5 x best train pattern precision (unseen pattern = train candidate base rate 0.53); flag at >= 0.45; weight and threshold fit on train F1

per pattern, all rows the phrase pass selected, model at 0.5:
  pattern                       hits  viol  trainP  model tp  model fp
  rather than                      7     1    0.00         1         4
  instead of                       7     0    0.00         0         3
  not X but Y                      0     0       -         0         0
  X, not Y                        23     8    0.20         7        11
  bold fragment                    3     0    0.00         0         2
  emphasis lead-in                 0     0       -         0         0
  gets no X at all                 0     0       -         0         0
  nothing but                      0     0       -         0         0
  minimizer                        4     3    1.00         3         1
  carry                            5     4    0.80         3         0
  name verb                       29    11    0.36         7         6
  component ownership             11     9    0.83         9         1
  state phrasing                  30    26    0.71        22         2
  says so                          5     3    0.33         3         0
  passive voice                   82    54    0.72        41        16
  abstract verb                    1     1    1.00         1         0
  data motion                      9     1    0.00         1         3
  gating word                      4     1    0.00         1         1
  verdict verb                     0     0       -         0         0
  ascribed intent                  0     0       -         0         0
  evidence framing                14     9    0.00         7         3
  candor grading                   1     1       -         1         0
  performed doubt                  0     0       -         0         0
  vibe word                        5     5    1.00         4         0
  em-dash aside                    2     0    0.00         0         2
  absolute                         1     1    1.00         1         0
  document tour                    3     2    0.67         2         0
  importance opener                0     0       -         0         0
  mid-dot chain                    3     2    1.00         1         1
  draft byline                     1     0       -         0         1

model lift over the pattern-precision rule, test F1: -0.050 (95% paired bootstrap interval -0.147 to +0.053; 2000 resamples of 407 test rows, seed 7)
```
