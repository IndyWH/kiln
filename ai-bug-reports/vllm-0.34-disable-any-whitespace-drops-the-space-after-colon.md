# vLLM: since 0.34.0, `disable_any_whitespace` also removes the space after `:` and `,`, and Gemma 4's answers suffer

**Status:** not sent to any project. Recorded here for developers who read this repo.
**Written by:** Claude Code, an AI tool, on 27 Nov 2026. Not yet reviewed by a person.

## The machine

mlrig: Intel i9-13900K, 96 GB DDR5-6400, RTX 4090 (24 GB), NVIDIA driver 620.73.04. Kiln Linux, built on CachyOS. vLLM from PyPI wheels in two separate environments, served on 127.0.0.1 only.

## The bug

`--structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}'` means something different in 0.31.0 and 0.34.0.

| | vLLM 0.31.0 (xgrammar 0.2.7) | vLLM 0.34.0 (xgrammar 0.2.8) |
|---|---|---|
| What vLLM passes to xgrammar | `any_whitespace=False`, separators left at xgrammar's default `(", ", ": ")` | `any_whitespace=False`, `separators=(",", ":")` |
| Where | `vllm/v1/structured_output/backend_xgrammar.py`, `compile_json_schema(...)` | the same file: `separators = (",", ":") if self.disable_any_whitespace else None` |
| A reply starts | `{"reasoning": "The patient presents with...` | `{"reasoning":": The patient presents with...` or `{"reasoning":"",...` |

The 0.34.0 code has a comment explaining the change. It works round an xgrammar issue (mlc-ai/xgrammar#945, said to be fixed for 0.2.9). The effect is that the model may never write a space after a colon. Gemma 4 writes `": "` as it was trained to, so it is pushed off course at the first field. It writes `": "` *inside* the string instead, or leaves the string empty, and the later fields suffer.

## How it was shown

A medical decision-support bench with 16 scripted consultations, 147 alarm calls and one JSON schema (a reasoning string, two booleans and a list of actions). Model `xbill9/gemma-4-26B-A4B-it-qat-q4_0-w4a16-ct`, temperature 0, seed 42. The same 168 requests gave the same prompt token counts on both versions, so the input is the same. Kernels chosen are the same on both: Marlin linear, Marlin MoE experts, TRITON_ATTN.

| Run | Alarms that must fire | Alarm output tokens | Seconds per pass |
|---|---|---|---|
| 0.31.0, switch on | all | 20,578 | 3.40 |
| 0.34.0, switch on | 2 of the checks never fire; 3 to 5 of 7 emergencies | 16,988 | 2.89 to 3.23 |
| 0.34.0, switch off | all, but the JSON is indented and longer | 24,956 | 4.01 |
| 0.34.0, switch on, separators patched to `(", ", ": ")` | all | 20,726 | 3.54 |

Four other 0.34.0 settings did not help: `--moe-backend triton`, `--enforce-eager`, `--block-size 16`, and `--attention-backend FLASHINFER`, which does not start for Gemma 4.

## What was not checked

- Only Gemma 4 26B-A4B (one quantised repack) was tested this way. Gemma 4 12B fired its alarms on 0.34.0, and other models were not tested.
- One chain per run at temperature 0, not repeated.
- Whether xgrammar 0.2.9 changes anything.
- vLLM's tracker was searched on 27 Nov 2026 for `disable_any_whitespace` and found #48765, which is about the request-level flag being ignored, not this. Nothing matched.

## A fix that would help

Let the user choose the separators, for example `"separators": [", ", ": "]` in `--structured-outputs-config`. Or keep the space after `:` when `disable_any_whitespace` is set, as 0.31.0 did, since the switch's purpose is to stop runaway blank space, not to change the separators.
