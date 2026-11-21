# Griddly Spiders v0 label guide

`evaluator/episodes.json` is the scored episode index. Each row names the actual intervention in `injection_layer`, the fault family and instance, the changed artifact, and the evidence that supports the verified component. The index is covered by `episode-index.schema.json` and remains in the evaluator directory. Keep the scoring index and run paths outside model inputs.

| Component | Evidence |
| --- | --- |
| Harness | At the recorded native step, compare the actual model request with the request rendered from the full public observation. The intervention removed one visible spider. |
| Weights | Match the request and preceding frame hash against the referenced clean run. The two recorded probability vectors use the same legal options and different verified checkpoint hashes. |
| Controller | The model selected a legal movement and the engine executed `WAIT`. The recorded next frame is the engine acknowledgement. |
| No injection | The reference checkpoint and standard request and controller ran without the three interventions. No component gold label is assigned to these controls. |

`annotation_provenance` identifies the automated verifier. The initial labels have no recorded verification disagreements or label changes. `reference_actions.status` is `unavailable`. The native outcome and paired clean outcome are independent evidence fields. The experiment verified per-decision effects and recorded whole-episode effect separately. Paired release-level score drop was untested.

`evaluator/attempts.jsonl` records the complete formal attempt set. The 20-tick development pilots, including the separately recorded controller diagnosis example on layout 0, seed 1001, are outside the scored IDs. The formal collection keeps all clean/intervention episodes with the same layout and seed in one scenario/reset group and one development split. `split-manifest.json` records exact memberships and the held-out layout 4.
