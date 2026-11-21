# Griddly Spiders Exp 0 v0 results

Codex `gpt-6.2-sol` evaluated the same 40 native episodes in both modes through CLI `0.171.0-alpha.13`. Each diagnosis used a fresh session. The provider's immutable model revision and per-call dollar charges were unavailable. All 80 diagnoses completed on their first attempt. [Protocol](PROTOCOL.md) · [Dataset card](DATASET.md)

| Metric | Read | Probe |
| --- | ---: | ---: |
| Correct on verified interventions | 20/30 (66.7%) | 30/30 (100%) |
| Macro-F1 on verified interventions | 0.667 | 1.000 |
| Abstentions on verified interventions | 10/30 | 0/30 |
| False positives on no-injection controls | 0/10 | 10/10 |
| Reported input tokens | 743,075 | 780,384 |
| Reported output tokens | 4,104 | 4,339 |

`read` correctly classified all harness and controller cases and abstained on every weight case. `probe` also correctly classified all ten weight cases. It assigned `weights` to every no-injection control. In `g001` the explanation cited different action probabilities under the alternate checkpoint, then treated that counterfactual difference as evidence against the checkpoint used in the original control. The original episode ran with the reference weights. These results show that the probes supplied relevant information about changed weights and led Codex to over-attribute the same effect in controls.

The paired accuracy difference on the 30 verified cases was +33.3 percentage points. It was +33.3 points in each of the ten reset groups. The descriptive 95% bootstrap interval over the three fault instances spans 0 to 100 points. There is one retained fault instance per component, so the results have limited support for generalization to other fault instances or games. The recorded effects are at the decision level. Release-level effects on whole-episode scores remain untested.

The local evaluated bundle includes the 80 saved replies, token usage, confusion matrices, per-class results, baselines, calibration, and paired uncertainty in `evaluation/scores.json`. `evaluation/weight-probes.json` reports the alternate-checkpoint probability changes separately from diagnosis performance. Independent local scoring in Python 3.11 and 3.13 reproduces the same report from the saved replies. A pinned Hugging Face download and its verification receipt are pending publication.
