# Griddly Spiders v0 delivery receipt draft

For parent issue [#174](https://github.com/HectorHHZ/llm-honing/issues/174). Fill the publication fields from the completed release before posting.

| Field | Value |
| --- | --- |
| Issue | #200 |
| GitHub release commit | Pending remote publication |
| Dataset | `honinglab/exp0-data`, `griddly-spiders/v0/` |
| Hugging Face commit | Pending remote publication |
| Alternate checkpoint artifact and immutable version | Pending separate artifact reference. The file and weights checksums are in `checkpoint-references.json`. |
| Fresh HF download and verification log | Pending the pinned HF revision. A clean local Python 3.13 check is recorded separately. |
| Scored set | 40 native episodes in 10 scenario/reset groups, 10 per intervention and 10 no-injection controls |
| Observation | `spiders-full-state-v1` |
| Diagnoser | `gpt-6.2-sol` via Codex CLI `0.171.0-alpha.13`, one fresh session per episode and mode |
| Recorded usage | `read` 743,075 input and 4,104 output tokens. `probe` 780,384 input and 4,339 output tokens. Per-call dollars unavailable. |
| Attribution | `read` 20/30 and `probe` 30/30 on verified interventions. |
| Controls | `read` 0/10 false positives and `probe` 10/10. All ten `probe` false positives asserted a weights fault. |

The evaluation uses one verified intervention instance per component. The probes helped classify the known weights interventions while prompting unsupported weights attributions on the no-injection controls. The results describe this v0 sample. See `RESULTS.md` and `evaluation/scores.json` for the full results and limits.
