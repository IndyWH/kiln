# Strata, local LLMs

Owner, 24 Nov 2026: local large models run on Strata (github.com/Niko1221/Strata, MIT, one developer, first release Sep 2026). Never Ollama. Strata keeps a MoE model's dense layers and hottest experts on the GPU and the rest in RAM; the SSD only if RAM runs short. Its Qwen3.8 packs also read a 28.8 GB n-gram table, from the SSD by default.

## Installed (v0.2.21; reviewer CONCERNS, answered)

- Not with install.sh (it fetches `latest`, unpinned, and runs the download's own update check). The release's two archives were downloaded by hand to ~/.cache/kiln-strata/v0.2.21, checked against SHA256SUMS.txt, read by the reviewer, then copied:
  - Terminal (Control) 0.1.68 to ~/.local/share/strata/terminal/0.1.68, `current` links to it. It carries its own Python 3.12.
  - Engine 0.1.67 CUDA 13 to ~/.local/share/strata/components/engine/0.1.67-linux-x86_64-cuda-cuda13/: the only place Strata looks (STRATA_ENGINE in its README does nothing). Strata checks its files against the pinned key 5d1bc23abbeffd0d at each start. Built for sm_75/86/89/120; the 4090 is sm_89.
- `~/.local/bin/strata` is Kiln's launcher, `config/strata/strata`: no update checks, no hand-over to a newer Control, no online model list, CUDA only, Hugging Face tokens unset. It runs Strata's bundled Python and strata.py directly, as Strata's own bin/strata does, because the disk guard misreads that script's shell pattern `/*)` as a disk (owner's choice).
- Models in ~/.local/share/strata/models, its own btrfs subvolume, so home snapshots do not pin 66 GB per model. Settings in ~/.config/strata, logs and run state in ~/.local/state/strata.
- Never: `strata update` without a review; `strata connect ... --write` (rewrites other apps' settings, Claude Code's included); `--access lan|cloudflare|tailscale`; the monitor's `u` and `w` keys.

## Running

    strata launch --plan --family qwen --model q2_0 --data-dir ~/.local/share/strata/models --vision off --mtp off --drafting off --parallel 1 --context 32k --backend nvidia --gpu 0 --access local --port 8080 --feed ~/.cache/kiln-strata/v0.2.21 --no-tui

Without `--plan` and with `--yes` it downloads, then serves on 127.0.0.1:8080 (no API key on loopback, so any local program can use it). `strata launch --status`, `strata launch --stop`. The plan found the RTX 4090 as GPU 1 (`--gpu 0` in Strata's own numbering) and the installed engine. Q2_0 is 66.4 GB: 37.6 GB of weights and the 28.8 GB table.

## First measurements (24 Nov 2026, Q2_0, table on the SSD, kernel 7.3.6)

- Loads in 15 s. Uses 23.4 GB of the 4090 and about 42 GB of RAM, the same at 32K and 128K context.
- Short answers: 131 to 150 tokens/s. The model thinks first (about 1,500 hidden tokens for a harder question), so those take about 11 s.
- 128K context: an 85K-token prompt was read in 12.2 s (6,900 tokens/s) and the answer came at 169 tokens/s; it found the one hidden sentence.
- Quality: logic and code right (the code was run and checked); a CachyOS question (why snapper rollback does not change what boots) answered fluently and wrongly (ZFS, limine.cfg). Check its specialist facts.
- Model maximum: 256K (trained); 512K only with rope scaling, which Strata calls experimental.

## Inkling-2-Mini SQ-20 (24 Nov 2026; reviewer CONCERNS, answered)

- Its own "shape engine", strata-inkling 0.1.67 CUDA 13, in ~/.local/share/strata/components/shapes/inkling2/engine/0.1.67-linux-x86_64-cuda-cuda13/ (signed by the same key). Every Inkling launch reads the update feed and would fetch a newer engine by itself: the launcher sets STRATA_UPDATE_FEED to the reviewed local copy, and STRATA_REQUIRE_SIGNED_COMPONENTS=1.
- 19.3 GB, "lossless", runs wholly on the 4090 (23.4 GB on the card at 128K, 7 GB RAM). Launch: `--family inkling-2-mini --model SQ-20 --drafting auto` (its DSpark drafter is inside the model; `dspark` is not a valid value). Qwen must be stopped first: the card holds one.
- The tokenizer.json in packs/inkling-2-mini-sq-20/tokenizer is a 250-byte summary Strata writes from the model file, not Hugging Face's 26 MB file, so its hash differs from Hugging Face's; that is expected.
- Same tests as Qwen Q2_0: short answers 128 to 197 tokens/s and far less thinking (78 to 402 hidden tokens), so 0.5 to 2.7 s against Qwen's up to 11 s. Puzzle and code right (code run and checked). The snapper question still wrong, though vaguer. Long text: 94K tokens read in 36 s (2,600/s, Qwen 6,900/s) and the answer after it came at only 20 tokens/s (Qwen 169); it found the hidden sentence.
- Use: Inkling for many short, quick answers; Qwen for long documents.

## Keeping graphics memory free

`--set vram-reserve-mib=N` keeps N MiB of the card free for other programs. Qwen Q2_0 with 10240: 13.9 GB on the card instead of 23.4; short answers 130 tok/s (was 146), code 120 (150), long text read at the same speed, the answer after it 114 (169).

## OpenConsult's engine bench (25 Nov 2026)

Whole card, context 16,384, on OpenConsult's local branch `strata-bench` (a `strata` kind: Strata's server gives llama.cpp's /props and timings). Full results in ~/Documents/strata-bench/RESULTS.md. Neither model is a candidate engine: 9 to 12 of 48 chains at temperature 0 failed, nearly all on the answer form, because Strata checks a json_schema answer after writing instead of holding the model to it (llama.cpp and vLLM hold it). Qwen Q2_0 met the time marks (typical pass 5.6 s; Gemma on vLLM 3.5 s); Inkling did not (7.7 s). On completed chains both fired every emergency alarm. Thinking off (`enable_thinking: false`) works on Inkling: 0 hidden tokens. A `systemd-run --user` launch of `strata launch --no-tui` needs `-p RemainAfterExit=yes`, or the engine dies when the launcher returns.

## Qwen3.8-Flash-Next IQ3_S as a coding agent (29 Nov 2026; reviewer CONCERNS, answered)

- The n-gram table (shard 2, 28.8 GB) is the same file for every Qwen size (setup.py ISTA_FILES, same sha256).
  `cp --reflink=always` of Q2_0's into models/IQ3_S/ under the IQ3_S name: no extra space, 54.8 GB to download
  instead of 83.6. Strata hashed it itself and wrote both .done marks with the pinned sums.
- Loads in 45 s; 23.4 GB of the card, about 56 GB of RAM. Writes at 102 to 116 tokens/s (Q2_0 131 to 150),
  reads long prompts at about 2,000 tokens/s. Served as `qwen3.8-flash-next-iq3_s`.
- Agents: Aider 0.86.2 (hash-pinned venv, ~/.local/share/strata-coding/aider-venv) and OpenCode 2.4.2 (Arch extra),
  each only ever run inside ~/Documents/strata-coding/fence.sh (lessons/network.md). Five small tasks:
  OpenCode 5 of 5, Aider 4 of 5 (one runaway think; passed on retry). ~/Documents/strata-coding/RESULTS.md.
- OpenCode 2 must run `--standalone` inside the fence: otherwise it uses a shared background server outside it.
- Never run an agent's code, or the checks on it, outside the fence.

## RustingStrata 1.4.5 against Strata (30 Nov 2026; reviewer CONCERNS, answered)

- Built from source (tag v1.4.5), crates fetched first, then `cargo build --offline` in a systemd-run fence with the
  network blocked; binary ~/.local/share/rustingstrata/1.4.5. It reads Strata's Qwen3.8 GGUF files directly.
  Only `bench` and `calibrate` were run: its `serve` without `--api-key` lets any local program download and run
  things (reviewer). Licence: not open source; never commit it to Kiln's repo.
- Strata won all but one cell on the same files: decode 1.2-1.5x on Q2_0, about 1.8x on IQ3_S, and long-prompt
  prefill 2-3x (Q2_0 32K: 7,041 against about 2,900 tok/s). RustingStrata won only IQ3_S with a short prompt.
  Its own headline numbers are from a 12 GB card. ~/Documents/rustingstrata-bench/RESULTS.md.
- Strata's IQ3_S wrote at 133-144 tok/s today, against 102-116 on 29 Nov: those earlier runs included thinking and
  agent prompts. Compare like for like on the same day.
