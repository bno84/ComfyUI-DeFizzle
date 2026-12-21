# Repeating noise and level fluctuations in ACE Music Flash and YuE2

In the clips we tested, two high-frequency artifacts were especially noticeable in ACE Music Flash and, to a lesser extent, in YuE2. Both can give vocal **S** and **F** sounds and cymbal tails a digitized fuzz, reminiscent of low-bitrate audio compression.

- **Repeating noise.** The same fine detail in the noise waveform recurs every 40 ms.
- **Periodic level fluctuations.** The same pattern of peaks and dips in the noise level recurs every 40 ms, even when the waveform itself changes.

![Four illustrations of six 40 ms intervals. First both the outline and grain repeat, then only the outline, then only the grain, and finally neither.](grain-labels.png)

The outline represents the noise level and the grain represents the waveform detail. The illustration exaggerates both patterns to show how they can occur together or independently.

## Evidence for a 40 ms period

**Waveform repetition.** We passed three seconds of random noise through the YuE2 encoder and decoder. We compared the treble waveform with delayed copies of itself. A correlation near zero means little similarity. An identical copy scores 1.

| Signal | 39 ms | 40 ms | 41 ms |
| --- | ---: | ---: | ---: |
| White noise, input | 0.002 | −0.001 | −0.001 |
| White noise, decoded | 0.004 | 0.039 | 0.008 |
| The same noise restricted to 5–12 kHz, input | 0.005 | −0.001 | −0.009 |
| Restricted noise, decoded | −0.004 | **0.503** | −0.001 |

The peak at 40 ms was much stronger for the isolated hiss. This happened without a music generation step. The round trip alone can’t separate the encoder’s contribution from the decoder’s. We measured normalized cross-correlation on mono audio high-passed at 5 kHz, excluding 100 ms at each end.

**Level fluctuations.** [tivins measured the changing level of 3–15 kHz audio in ACE Music Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash/issues/111#issuecomment-7840012107) and found sharp peaks at multiples of 25 Hz, the rate of a 40 ms cycle. We repeated the analysis on ACE and YuE2 tracks. On one ACE vocal track, the 275 Hz peak in the level fluctuations had 253 times the local median power. That’s eleven fluctuations per cycle.

[Hissyfilter’s author tested the timing directly](https://huggingface.co/mcnameface/ACE-Music-v1-Flash-hissyfilter/blob/main/RECIPE.md). Fitting ACE latents to reproduce the decoder’s own audio gave a phase-advance error of 0.03 at 4–12 kHz. Shifting the target by just 20 ms raised it to 1.10. This points to a timing constraint in the decoder. Whether it explains both patterns remains open.

## Why try replacing noise?

[MPEG-4 AAC research on perceptual noise substitution](https://aes.org/publications/elibrary/elibrary-page/?id=8460) offers a reason. Different samples of noise can sound alike if their energy follows a similar pattern across frequency and time. That suggests we could replace repeating grain while preserving the sound of the consonant or cymbal.

The [AudioLabs AAC listening examples](https://www.audiolabs-erlangen.de/content/resources/aesCodingTutorial/pns.html) also show where that assumption breaks down. Substitution that works on a pop mix can damage glockenspiel attacks and voiced speech. The examples isolate what happens when the encoder protects tones and rapid level changes.

## What changed in our tests

On one 12-second ACE vocal excerpt, correcting the level ripple alone barely changed waveform repetition. Replacing repeating noise reduced both measures.

| Experiment | Waveform repetition | Level ripple |
| --- | ---: | ---: |
| Untreated | 0.146 | 0.218 |
| Level correction | 0.135 | 0.152 |
| Selective noise replacement | 0.046 | 0.134 |
| Both | 0.046 | 0.116 |

These are averages over 4–16 kHz audio. Repetition measures absolute correlation between adjacent 40 ms intervals. Ripple measures recurring power variations at multiples of 25 Hz from 75 to 1,200 Hz.

Across six selected excerpts, combining the two treatments reduced repetition on all six and ripple on five. Forcing replacement across the treble on a metal track softened drum attacks and gave cymbals a swishing tail.

Neither measure reliably distinguishes audible damage from musical repetition. We have no measured false-positive or miss rates. The underwater quality of some processed cymbal tails also remains poorly captured by either measure.

## How audible was the level correction?

In a separate four-second test on the ACE vocal *Follows*, level correction alone reduced measured ripple by 44%. The change was barely audible. Selective noise replacement made a much clearer difference to the F in “follows.”

On the YuE2 jazz excerpt, level correction alone slightly increased the ripple. At the strongest setting tested, ripple exceeded the untreated level on all six excerpts. On *Djent*, we also heard a wobble and a shift in tonal balance.

How much the level ripple contributes to the perceived fizzle independently of waveform repetition remains an open question.
