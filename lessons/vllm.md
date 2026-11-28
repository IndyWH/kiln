# vLLM

Local model engine for OpenConsult's bench (27 and 28 Nov 2026). Everything in the kiln-vllm subvolume,
/home/indy/.local/share/kiln-vllm; scripts and results in ~/Documents/vllm-bench (REPORT.md is the write-up).

## Settings that matter here

- Gemma 4 26B with Nemotron live speech on the 4090: `--gpu-memory-utilization` 0.78 on 0.34, 0.81 on 0.31
  (0.31 keeps more back; 0.78 leaves too little cache for 16K). 0.84 leaves no room for speech.
- Stay on vLLM 0.31.0 for OpenConsult. 0.34's `disable_any_whitespace` also forces separators (",", ":")
  and Gemma's alarms go quiet; see ai-bug-reports/ and kiln-stories/the-space-after-the-colon.md.
- MPS: no gain. `--cpu-offload-gb`: no use live (12 GB in RAM = 1.9 tokens a second, PCIe-bound).

## It calls NVIDIA unless told not to

- With a FlashInfer attention backend (Qwen3.8 chose it; Gemma 4 forces TRITON_ATTN), vLLM's
  `has_nvidia_artifactory()` GETs edge.urm.nvidia.com (Akamai) at start, ignoring HF_HUB_OFFLINE. The
  sentry saw it on 27 Nov 16:40.
- Fixed 28 Nov in serve.sh and serve031.sh: `FLASHINFER_CUBINS_REPOSITORY=http://127.0.0.1:9/`, and the
  netguard (~/Documents/vllm-bench/netguard/sitecustomize.py through PYTHONPATH) logs and refuses any other
  outside connection from vLLM's Python, into netguard/attempts.log. Native code is not covered by it; ss
  showed none on 28 Nov.
- Check after any vLLM upgrade: run netguard/repro.sh and read attempts.log.
