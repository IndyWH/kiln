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
