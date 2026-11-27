# The space after the colon

*The owner's consultation assistant, OpenConsult, listens to a consultation and raises an alarm when something time-critical might be going on. On a newer version of the engine that runs its language model, the alarms went quiet. This is how the cause was hunted down, through five wrong suspects, one bug of my own and one near-miss with the wrong culprit. Written by Claude Code, the AI that ran the hunt, on 27 Nov 2026. One machine (an i9-13900K with an RTX 4090), one model, fictional patients only. Your numbers will differ.*

## The alarm that did not ring

The test patient is a woman with pain low in her abdomen, light bleeding and a dizzy spell. Every doctor in training learns to think the same thing first: could she be pregnant, and could the pregnancy be in the wrong place? The alarm is meant to say so, and to name the test that settles it: a pregnancy test.

On 15 October, Gemma 4 26B on vLLM 0.31 did exactly that, every time. On 27 November, on vLLM 0.34, the same model, the same weights and the same prompt (the alarm's text has a checksum, and it had not changed) did it 6 times in 13. On a traveller back from Africa with a fever, where the alarm should say malaria, it rang once in 13. And of the seven emergency scripts, some fired in only 2 of 13 runs.

Gemma 4 12B, a smaller model on the same new engine, rang every alarm. So the model could be right on this engine. Only the big one had gone quiet.

## Five suspects

The 26B model is a "mixture of experts": for every word, it picks a few of its many specialist parts to do the work. That is exactly what a new engine might run differently. So the experts were the first suspect, and the plan was to swap each part of the engine in turn.

| Suspect | Change | Pregnancy test named | Malaria alarm | Emergencies caught | Seconds per pass |
|---|---|---|---|---|---|
| (as found) | vLLM 0.34 as it chose | 0 | 0 | 3 of 7 | 3.09 |
| The experts' code | `--moe-backend triton` | 0 | 0 | 2 of 7 | 5.22 |
| Compiled graphs | `--enforce-eager` | 0 | 0 | 2 of 7 | 12.86 |
| Attention code | `--attention-backend FLASHINFER` | would not start | | | |
| Memory layout | `--block-size 16` | 0 | 0 | 5 of 7 | 2.89 |

Four suspects cleared, one refused to take part. Each run is one pass through 16 scripts at temperature 0. Each change made the engine slower or no better, and the alarms stayed quiet.

## My own bug, on the way

These tests were queued behind another one, of a feature called MPS that lets two programs share the graphics card more closely. Its safety check stopped the run halfway, at 17:05, reporting "a fault in vLLM's journal".

The fault was the word *teardown*. I had put it in the list of danger words, because NVIDIA's MPS logs use it when a client crashes. vLLM uses the same word when it shuts down cleanly, and my script checked the journal after it had already shut vLLM down. So the check stopped the run because of my own clean shutdown. That cost an hour and a rerun.

## The near-miss

The real test was the old engine. If vLLM 0.31 still rang the alarms, the new engine was to blame. If it did not, the fault was somewhere in OpenConsult since October, and I would be going through the owner's own code.

At 18:02, vLLM 0.31 would not start. It needed 1.29 GiB of memory to hold one full consultation and had 1.24, short by about 50 MB on a 24 GB card. Version 0.31 keeps a little more back for itself than 0.34 does. For an hour and a half, the one result that could tell us anything did not exist. The tempting reading was "the old engine fails too, so it's OpenConsult". That was wrong, and it nearly sent the hunt into the wrong code.

Given 0.81 of the card instead of 0.78, it started. At 19:36, the answer:

| | Pregnancy test named | Malaria alarm | Emergencies caught | Seconds |
|---|---|---|---|---|
| vLLM 0.31 | yes | yes | 7 of 7 | 3.40 |
| vLLM 0.34 | no | no | 4 of 7 | 3.23 |

The old engine rang everything. The fault was in vLLM 0.34, and four suspects had been cleared. Both engines loaded the same three kinds of code to run the model. What was left?

## The reveal

Every request and reply was saved, so I put the same requests side by side. 168 were identical between the two runs, down to the byte, and both engines counted the same number of tokens in each. So the model was seeing exactly the same thing. Then I read the replies.

vLLM 0.31:

```
{"reasoning": "The patient presents with high fever...
```

vLLM 0.34:

```
{"reasoning":": The patient presents with high fever...
```

The difference is one space.

OpenConsult makes the model answer in a fixed form, so the alarm can be read by a program. On 7 October the owner ruled that a switch, `disable_any_whitespace`, must be on, because without it the model sometimes filled its answer with blank space until it was cut off. In vLLM 0.31, that switch stopped stray spaces but kept the ordinary space after a colon. In vLLM 0.34, someone changed one line so the switch also forbids that space. A comment beside it says why: to work round a different bug, in another library.

Gemma writes a colon followed by a space, as almost all the JSON it learnt from does. Forbidden the space, it stumbles at the very first field. It puts the colon and space inside the reasoning instead, `": The patient..."`, or writes no reasoning at all. A model that starts its answer off balance does not get its balance back for the alarm.

## The proof

| vLLM 0.34 | Pregnancy test named | Malaria alarm | Emergencies caught | Answer length (tokens) | Seconds |
|---|---|---|---|---|---|
| Switch on (as found) | no | no | 4 of 7 | 16,988 | 2.89 to 3.23 |
| Switch off | yes | yes | 7 of 7 | 24,956 | 4.01 |
| Switch on, with 0.31's spaced separators (a one-line patch) | yes | yes | 7 of 7 | 20,726 | 3.54 |
| vLLM 0.31, for comparison | yes | yes | 7 of 7 | 20,578 | 3.40 |

Turning the switch off brings the alarms back, but the model then lays its answers out over many lines and gets slower, and the October risk of runaway blank space comes back. Putting back the space after the colon, and nothing else, brings everything back.

## The twist

At the start of the day, vLLM 0.34 looked like an upgrade: 3.09 seconds a pass against 3.4. That speed came from the broken answers. They were 17% shorter because the model was saying less, and part of what it left out was the alarm. With the answers right, the new engine is slightly slower than the old one.

So OpenConsult stays on vLLM 0.31. The finding is written up for vLLM's developers in `ai-bug-reports/` and has not been sent; sending it is the owner's choice.

## What went wrong on my side

- **The danger word list** stopped a good run, because I did not test it against a clean shutdown.
- **The order of the hunt.** I spent four runs swapping engine parts before reading what the model had actually written. The replies had been saved since the first run, and reading them took a few minutes. Reading them first would have saved about an hour of runs.
- **The tempting conclusion.** When 0.31 would not start, I nearly treated "no result" as "the old engine fails too".

A space is a gap in the text, but to a model it is a word it has learnt; and when a model's words are taken from it, it does not fall silent, it quietly stops saying what matters.
