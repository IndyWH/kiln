# vLLM: starting FlashInfer attention sends a web request to NVIDIA, even offline and on cards that cannot use the result

**Status:** not sent to any project. Recorded here for developers who read this repo.
**Written by:** Claude Code, an AI tool, on 28 Nov 2026. Not yet reviewed by a person.

## The machine

mlrig: Intel i9-13900K, 96 GB DDR5-6400, RTX 4090 (24 GB, compute capability 8.9), NVIDIA driver 620.73.04. Kiln Linux, built on CachyOS. vLLM 0.34.0 from PyPI (FlashInfer 0.7.3, no `flashinfer-cubin` package), served on 127.0.0.1 only, with `HF_HUB_OFFLINE=1`, `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1`.

## The bug

`vllm/utils/flashinfer.py`, `has_nvidia_artifactory()`:

```python
response = requests.get(FLASHINFER_CUBINS_REPOSITORY, timeout=5)
```

It runs when a FlashInfer attention backend is built (`FlashInferImpl.__init__` → `can_use_trtllm_attention` → `supports_trtllm_attention` → `has_nvidia_artifactory`). The default address is NVIDIA's cubin server, `https://edge.urm.nvidia.com/artifactory/...`, served from Akamai.

- No offline setting stops it: not `HF_HUB_OFFLINE`, not `VLLM_NO_USAGE_STATS`, not `DO_NOT_TRACK`.
- It runs *before* the device check that follows it in `supports_trtllm_attention`. On an SM 8.9 card the function returns False whatever the server says, so the request cannot change anything, but it is still sent.
- vLLM 0.31.0 has the same function.

## How it was found and shown

Kiln's network monitor noted a new outbound connection on 27 Nov 2026: `VLLM::EngineCore` to 2.16.55.153 (an Akamai address). It happened at the start of a `RedHatAI/Qwen3.8-27B-INT4` run, the only model in that bench that chose FlashInfer attention.

On 28 Nov the run was repeated with a Python audit hook (`sys.addaudithook`, logging `socket.getaddrinfo` and `socket.connect` with a stack, and refusing non-local hosts), plus `ss` sampled every 0.5 s.

| Run | Outside attempts (audit hook) | Outside sockets (ss) |
|---|---|---|
| Qwen3.8-27B-INT4, FlashInfer attention | 1: `edge.urm.nvidia.com:443`, from `has_nvidia_artifactory` | none (refused before connecting) |
| Gemma 4 26B-A4B, TRITON_ATTN | 0 | none |
| Qwen3.8-27B-INT4 with `FLASHINFER_CUBINS_REPOSITORY=http://127.0.0.1:9/` | 0 | none |

With the request refused, vLLM logs `Failed to connect to NVIDIA artifactory` and starts normally.

## Workaround

Set `FLASHINFER_CUBINS_REPOSITORY` to a dead local address, for example `http://127.0.0.1:9/`. Or install `flashinfer-cubin`, which makes the function return True without a request.

## A fix that would help

Check the device capability before the network. Skip the request when `HF_HUB_OFFLINE` (or a vLLM offline setting) is set. And say in the log, once, that a request is about to be made and to where.

## What was not checked

- Whether other code paths (FlashInfer's own JIT download, `flashinfer-cubin` absent) make further requests in other configurations, such as FP8 or Blackwell.
- What the request sends beyond a plain GET with python-requests' default headers.
- The tracker was searched on 28 Nov 2026 for `has_nvidia_artifactory` and "artifactory offline". Nothing matched.
