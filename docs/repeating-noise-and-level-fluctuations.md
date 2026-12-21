# Repeating noise and level fluctuations in ACE Music Flash and YuE2

In the clips we tested, two high-frequency artifacts were especially noticeable in ACE Music Flash and, to a lesser extent, in YuE2. Both can give vocal **S** and **F** sounds and cymbal tails a digitized fuzz, reminiscent of low-bitrate audio compression.

- **Repeating noise.** Fine detail in the noise waveform can recur after 40, 80 or 120 ms.
- **Periodic level fluctuations.** The same pattern of peaks and dips in the noise level recurs every 40 ms, even when the waveform itself changes.

![Four illustrations of six 40 ms intervals. First both the outline and grain repeat, then only the outline, then only the grain, and finally neither.](grain-labels.png)

The outline represents the noise level and the grain represents the waveform detail. The illustration exaggerates both patterns to show how they can occur together or independently.

## When 40 ms misses the repeat

We varied only the diffusion seed and measured the same 200 ms passage of an ACE Music Flash vocal (*Follows*, 24.96–25.16 s). Each column compares the waveform above 5 kHz with a delayed copy of itself. A correlation near zero means little similarity. An identical copy scores 1.

| Render | 40 ms | 80 ms | 120 ms |
| --- | ---: | ---: | ---: |
| A | **0.27** | 0.07 | 0.14 |
| B | −0.08 | **0.56** | 0.08 |
| C | −0.05 | 0.18 | **0.55** |
| D | 0.09 | 0.01 | **0.33** |

In B and C, the strongest match was two or three frames away. A 40 ms score alone would miss it. Longer matches are ambiguous too. At 125 BPM, 120 ms is a sixteenth note.

## Evidence for a 40 ms grid

**YuE2 round trip.** We passed three seconds of white noise through the encoder and decoder, then repeated the test with the same noise filtered to 5–12 kHz. No music generation was involved.

| Signal | 40 ms correlation, input → decoded | Peak in 50 ms windows, decoded |
| --- | ---: | ---: |
| White noise | −0.001 → 0.039 | 0.976 |
| Filtered hiss | −0.001 → 0.503 | 0.896 |

The whole-clip result hides brief, strong repeats in white noise. For the filtered hiss, shifting the delay by just 1 ms dropped the decoded correlation to −0.004 at 39 ms and −0.001 at 41 ms. We measured mono audio above 5 kHz, trimming 100 ms from each end for the whole-clip comparison.

**Context mattered.** In four further YuE2 trials, adding low-frequency music before encoding reduced the hiss’s mean 40 ms correlation from 0.776 to 0.006 in the 6–11.5 kHz band. Mixing the backing in after decoding left it at 0.776.

**Level fluctuations.** [tivins measured the changing level of 3–15 kHz audio in ACE Music Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/111#issuecomment-7840012107) and found sharp peaks at multiples of 25 Hz, the rate of a 40 ms cycle. Repeating that analysis, we found a peak at 275 Hz (the 11th harmonic) on ACE’s *Certain* at 253 times the local median power. YuE2 track 1199 had a peak at 325 Hz at 145 times the local median.

[Hissyfilter’s author tested the timing directly](https://huggingface.co/mcnameface/ACE-Music-v1-Flash-hissyfilter/blob/main/RECIPE.md). Fitting ACE latents to reproduce the decoder’s own audio gave a phase-advance error of 0.03 at 4–12 kHz. Shifting the target by just 20 ms raised it to 1.10. This points to a timing constraint in the decoder. Whether it explains both patterns remains open.

## Why try replacing noise?

[MPEG-4 AAC research on perceptual noise substitution](https://aes.org/publications/elibrary/elibrary-page/?id=8460) offers a reason. Different samples of noise can sound alike if their energy follows a similar pattern across frequency and time. That suggests we could replace repeating grain while preserving the sound of the consonant or cymbal.

The [AudioLabs AAC listening examples](https://www.audiolabs-erlangen.de/content/resources/aesCodingTutorial/pns.html) also show where that assumption breaks down. Substitution that works on a pop mix can damage glockenspiel attacks and voiced speech. The examples isolate what happens when the encoder protects tones and rapid level changes.

## What changed in our tests

On a 12-second excerpt of *Certain*, correcting the level ripple alone barely changed waveform repetition. Replacing repeating noise reduced both measures.

| Experiment | Waveform repetition | Level ripple |
| --- | ---: | ---: |
| Untreated | 0.146 | 0.218 |
| Level correction | 0.135 | 0.152 |
| Selective noise replacement | 0.046 | 0.134 |
| Both | 0.046 | 0.116 |

These are averages over 4–16 kHz audio. Repetition measures absolute correlation between adjacent 40 ms intervals. Ripple measures recurring power variations at multiples of 25 Hz from 75 to 1,200 Hz.

Across four ACE and two YuE2 excerpts, combined treatment reduced **40 ms** repetition on all six. Ripple fell on five and rose slightly on YuE2 jazz. Forcing replacement across the treble on a metal track softened drum attacks and gave cymbals a swishing tail.

Neither measure reliably distinguishes audible damage from musical repetition. We have no measured false-positive or miss rates. The underwater quality of some processed cymbal tails also remains poorly captured by either measure.

## How audible was the level correction?

In listening comparisons on *Follows*, level correction alone was barely audible. Selective noise replacement sounded more natural.

A separate strength sweep used four-second excerpts. At 1×, level correction alone reduced measured ripple on *Follows* by 44%. At 1.5×, ripple was lowest on five of six excerpts. YuE2 jazz started with the least ripple and increased at every strength tested. At 4×, ripple exceeded the untreated level on all six. We heard a shift in tonal balance and new wobble, especially on *Djent*.

How much the level ripple contributes to perceived fizzle independently of waveform repetition remains open.
