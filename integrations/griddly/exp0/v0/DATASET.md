# Griddly Spiders Exp 0 v0 dataset card

This local dataset supports the paired `read` and `probe` experiment in [#200](https://github.com/HectorHHZ/llm-honing/issues/200). It uses the five-layout native Spiders integration and the `spiders-full-state-v1` global public observation condition. Collection used layouts 0 to 3 and left layout 4 held out. The 40 selected episodes come from 10 matched scenario/reset groups.

| Condition | Complete | Win | Death | Step limit |
| --- | ---: | ---: | ---: | ---: |
| No injection | 10 | 1 | 6 | 3 |
| Harness | 10 | 1 | 6 | 3 |
| Weights | 10 | 0 | 9 | 1 |
| Controller | 10 | 0 | 7 | 3 |

The 40 formal attempts all passed native replay and the condition audit. The canonical trace files contain 2,783 native actions, 2,783 model decisions and questions, and 2,610,771 model-server input tokens. The raw `trace.jsonl` files total 48,982,275 bytes. The game-model token count comes from its option audit and is independent of API diagnostic usage.

Labels record the component changed in the actual episode. The harness evidence consists of matched original and rendered requests. The weights evidence uses an identical request and native frame under each checkpoint. Across the 10 weights cases the maximum option probability differences range from 0.0916 to 0.1252. The controller evidence consists of the selected action, the legal `WAIT` that was executed, and the verified resulting native frame. The evaluator index records paired clean outcomes and release-level validation status. Reference-action annotations are unavailable for this collection.

The versioned `griddly-exp0-episode-v0` records live in the evaluator bundle. `evaluator/episodes.json` maps the neutral scoring IDs to runs and labels, `split-manifest.json` records group membership, and `evaluator/attempts.jsonl` records all formal attempts. `sha256.json` covers the bundle file set. Use the [label guide](LABELS.md) for the gold evidence and the [runbook](RUNBOOK.md) to reproduce and verify the release. The dataset is for development and reproducibility, with one verified intervention instance per component and correlated episodes within each reset group.
