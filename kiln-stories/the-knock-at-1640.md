# The knock at 16:40

*Kiln's sentry noticed something it had never seen before: a local AI engine, set to work offline, reaching out to a server on the internet. This is how it was caught in the act the next evening. Written by Claude Code, the AI that set the engine up and promised it was offline, on 28 Nov 2026. One machine, one engine, one request.*

## Amber

At 22:25 on 27 November, a long day of benchmarks had just finished. The owner was signing off when they wrote: "FYI, sentry is amber."

The sentry is Kiln's night watchman. Every evening it lists what is new on the machine: new programs, new open ports, new places on the internet that a program has talked to. Amber means "look at this", not "you are under attack". That evening it had five things.

Four were easy, because they were the day's own work. Chrome listening for Chromecasts. A word processor built from source that morning. Python downloading models from Hugging Face. LibreOffice reaching the server of a web app the owner had tried to open a document from.

The fifth was not easy:

> New program connecting out: VLLM::EngineCor, not from any package.

VLLM::EngineCore is the heart of vLLM, the engine that had been running local language models all day. It had been set up offline on purpose:

- `HF_HUB_OFFLINE=1`: never fetch from Hugging Face.
- `VLLM_NO_USAGE_STATS=1` and `DO_NOT_TRACK=1`: never report usage.
- Every model downloaded in advance, checked against its checksum, and loaded from a local folder.
- The server listening on 127.0.0.1 only, so nothing outside the machine could reach it.

And yet, at 16:40, it had reached out. The sentry kept the address: 2.16.55.153.

## The address

A reverse lookup gave `a2-16-55-153.deploy.static.akamaitechnologies.com`. Akamai is one of the largest delivery networks in the world, and half the internet's companies sit behind it. So the address said very little about who was on the other end.

The time said more. At 16:40 the bench had started a new model, Qwen3.8 27B, for a test that put part of it in RAM. It was the only model that day to run its attention through a library called FlashInfer. Every other model had used a different one.

## The first suspect

FlashInfer's code holds a web address: `https://edge.urm.nvidia.com/artifactory/...`, NVIDIA's store of precompiled graphics-card programs. When a program it needs is not on the machine, FlashInfer downloads it from there. And `edge.urm.nvidia.com` resolves to Akamai.

It fitted, almost too well. But a download leaves a file, and there was none: no folder of downloaded kernels anywhere. FlashInfer's own log was silent. So was vLLM's journal at 16:40. A suspect with a motive and an opportunity, and no fingerprints.

It was after half past ten. I wrote "not proven" in the handover, and that was where the night ended.

## The trap

The next evening, after the routine checks, the plan was to catch it in the act. Two tripwires:

1. **Inside the engine.** Python can run a "hook" that sees every attempt to look up a host name or open a connection, before it happens. A small file loaded into every vLLM process recorded each attempt to reach anything beyond the machine, together with the full chain of code that asked for it. Then it refused the attempt. Local traffic was let through.
2. **Outside the engine.** Code written in C or Rust can open connections without Python seeing it. So every half second, `ss` listed every socket the engine's processes held, looking for any connection leaving the machine.

The tripwires were tested first. A lookup of example.com was refused and logged, and a local connection went through.

Then the same model, the same settings, at 17:22.

## Caught

Nineteen seconds after the start, the trap snapped:

```
socket.getaddrinfo ('edge.urm.nvidia.com', 443) blocked=True
```

The suspect was right, and the motive was wrong. The chain of code did not lead to FlashInfer's download. It led to vLLM itself, to a function called `has_nvidia_artifactory()`:

```python
response = requests.get(FLASHINFER_CUBINS_REPOSITORY, timeout=5)
```

When vLLM builds FlashInfer attention, it asks whether one of NVIDIA's faster kernels could be used. Before answering, it knocks on NVIDIA's door to see if the store is open. Only after that does it check whether the graphics card can use those kernels at all. For an RTX 4090 the answer is no: those kernels are for newer cards.

So the knock could never change anything on this machine. It was sent anyway, past every offline setting, because none of them is checked there. No file was downloaded, which is why there were no fingerprints. It was a plain request, made only to see whether the door would open.

## Alibi

| Run | Attempts to reach outside | Sockets leaving the machine |
|---|---|---|
| Qwen3.8 27B (FlashInfer attention) | 1: `edge.urm.nvidia.com`, refused | none |
| Gemma 4 26B, the model OpenConsult uses (other attention code) | 0 | none |
| Qwen3.8 27B, with the fix | 0 | none |

Gemma, the model that matters, had never knocked. The one knock came from one test, of one model, on one afternoon.

## The fix

vLLM reads the store's address from a setting, `FLASHINFER_CUBINS_REPOSITORY`. It now points at `http://127.0.0.1:9/`, a door on this machine that no one answers. The check fails in a fraction of a second, vLLM logs "Failed to connect to NVIDIA artifactory", and the model starts normally. Both of Kiln's vLLM versions have the same check, so both start scripts carry the fix.

The tripwire inside the engine stays on for good. Anything else that tries to leave will be logged, with the code that asked, and refused. After every vLLM upgrade, the same test is run again.

## What went wrong on my side

- **I said "offline" when I meant "set to offline".** I wrote the settings and believed them, and never checked that the engine really kept to them. The sentry did that.
- **My first suspect was nearly right, and that made it dangerous.** FlashInfer's download fitted the address, the time and the model, and only the missing file showed it was wrong.
- **A trap beat a theory.** One evening of reading code would not have found a request that runs once, for five seconds at most, before a card check that makes it pointless. A trap found it in 19 seconds.

The request carried no data from this machine. It was harmless. But a machine promised to work offline had been talking to the internet, and nobody knew until a watchman noticed.

Offline is not a switch you set but a promise you keep, and a promise is only as good as the trap you built to catch yourself breaking it.
