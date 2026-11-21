# Griddly Spiders Exp 0 v0 runbook

Run these commands from the repository root with the pinned Griddly environment from the [local integration README](../../README.md#setup). In PowerShell, set `$game` to `integrations/griddly/.venv/Scripts/python.exe`. Use an empty or resumable, gitignored collection directory. Each completed episode is verified after collection.

## Capture and audit

Start the [NanoJev decision server](../../README.md#use-the-repositorys-nanojev-model) with `--nanojev-inference reference` and the model pins in the protocol. Run the clean and alternate weights sequentially when sharing one GPU. The alternate server uses a `--checkpoint-manifest` with the separately stored trained checkpoint. The collector checks the server-reported weight SHA-256 before and after each episode. Keep the source bytes used at collection time for native replay. A dataset bundle contains their snapshots.

```powershell
$game = 'integrations/griddly/.venv/Scripts/python.exe'
$collection = 'runs/griddly/issue200-v0'
& $game -B -m integrations.griddly.exp0.v0.collect_set $collection --condition no_injection harness controller --endpoint http://127.0.0.1:8823
& $game -B -m integrations.griddly.exp0.v0.collect_set $collection --condition weights --endpoint http://127.0.0.1:8824
& $game -B -m integrations.griddly.exp0.v0.audit_set $collection "$collection/audit"
```

Use `--reserve` for a checkpoint and condition that needs reserve attempts. Audit into a new directory when incorporating more attempts. Retain all evaluation evidence, including partial `trace.jsonl` and `error.json` records. The evaluator index maps neutral IDs to adjudicated episodes and contains the gold answers. Restrict the diagnosis path to the outputs in the next block.

## Prepare model inputs

If the shared probe Git object is missing, fetch `refs/heads/feat/counterfactual-probe` from the upstream repository and check that revision `a151596a329bc8c8f76e14de470614bd3b28d165` is available. The current experiment adapter uses the identity checker at that revision. Capture the requests under both checkpoints in separate sessions.

```powershell
$index = "$collection/audit/episodes.json"
& $game -B -m integrations.griddly.exp0.v0.diagnosis_inputs $collection $index "$collection/read-inputs.jsonl"
& $game -B -m integrations.griddly.exp0.v0.probes $collection $index "$collection/probe-reference.jsonl" capture --checkpoint-role clean --endpoint http://127.0.0.1:8823
& $game -B -m integrations.griddly.exp0.v0.probes $collection $index "$collection/probe-alternate.jsonl" capture --checkpoint-role alternate --endpoint http://127.0.0.1:8824
& $game -B -m integrations.griddly.exp0.v0.probes $collection $index "$collection/probes" compare --reference-capture "$collection/probe-reference.jsonl" --alternate-capture "$collection/probe-alternate.jsonl"
```

## Run the Codex comparison

Use a single Codex model ID for both modes. Run `codex login status` under the same operating-system account that will launch the CLI. The host and an isolated execution account can have different authentication states. Verify one development example before starting the scored run. The runner passes only the [prompt](diagnosis_prompt.txt), [schema](diagnosis_schema.json), and mode-specific inputs to each new session. It preserves raw events and the token usage available from the CLI. Subscription-based calls may lack per-call dollar charges.

```powershell
& $game -B -m integrations.griddly.exp0.v0.diagnose_codex "$collection/read-inputs.jsonl" "$collection/codex-read" --mode read --model $model
& $game -B -m integrations.griddly.exp0.v0.diagnose_codex "$collection/read-inputs.jsonl" "$collection/codex-probe" --mode probe --probes "$collection/probes/probe-inputs.jsonl" --model $model
```

## Offline scoring and release

```powershell
& $game -B -m integrations.griddly.exp0.v0.score $index "$collection/codex-read/diagnoses.jsonl" "$collection/codex-probe/diagnoses.jsonl"
& $game -B -m integrations.griddly.exp0.v0.bundle prepare $collection "$collection/audit" "$collection/dataset-bundle"
& $game -B -m integrations.griddly.exp0.v0.bundle verify "$collection/dataset-bundle"
& $game -B -m integrations.griddly.exp0.v0.bundle evaluated $collection "$collection/audit" "$collection/evaluated-bundle"
```

Package the dataset, raw evidence, capture and diagnostic results, file hashes, source/version pins, and a machine-readable score report. Deliver under `griddly-spiders/v0/` in `honinglab/exp0-data`. Record the exact GitHub and Hugging Face commits and the alternate checkpoint artifact reference. On a fresh checkout and environment, download that revision, verify the file hashes and episode index, and rerun the offline score command on the saved replies. Use the resulting verification log and frozen Codex run record for the [#174 result receipt](https://github.com/HectorHHZ/llm-honing/issues/174).

For an existing downloaded snapshot, set `$bundle` to its `griddly-spiders/v0` directory and run from the pinned code checkout.

```powershell
& $game -B -m integrations.griddly.exp0.v0.bundle verify $bundle
& $game -B -m integrations.griddly.exp0.v0.score "$bundle/evaluator/episodes.json" "$bundle/evaluation/read/diagnoses.jsonl" "$bundle/evaluation/probe/diagnoses.jsonl"
```

Compare the offline JSON output to `evaluation/scores.json` in the snapshot.
