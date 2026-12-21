# Repeating noise and level fluctuations in ACE Music Flash and YuE2

In the clips we tested, two high-frequency artifacts were especially noticeable in ACE Music Flash and, to a lesser extent, in YuE2. Both can make vocal **S** and **F** sounds and cymbal tails sound rough or buzzy.

- **Repeating noise.** The same fine detail in the noise waveform recurs every 40 ms.
- **Periodic level fluctuations.** The same pattern of peaks and dips in the noise level recurs every 40 ms, even when the waveform itself changes.

![Four illustrations of six 40 ms intervals. First both the outline and grain repeat, then only the outline, then only the grain, and finally neither.](grain-labels.png)

The outline represents the noise level and the grain represents the waveform detail. The illustration exaggerates both patterns to show how they can occur together or independently.

## Detection and mitigation

| Pattern | What DeFizzle measures | How it responds |
| --- | --- | --- |
| Level fluctuations | Peaks and dips in band power that recur at the same point in a 40 ms cycle | Adjusts gain in each frequency band according to how consistently neighboring blocks predict the pattern. |
| Repeating noise | Similarity across treble frequencies at a 40 ms delay, with supporting evidence at 80 and 120 ms | Subtracts part of the repeating signal and adds noise shaped by the local spectrum and stereo balance. |

Pitched notes can also repeat at 40 ms. Short bursts may end before a repeat is measurable. We haven’t established false-positive or miss rates, or a score that predicts whether an artifact is audible.

## Measurements

The [monitor](../README.md#defizzle-monitor) tracks waveform correlation and periodic power fluctuations in the 4–16 kHz band. Lower values mean less of the measured pattern. Neither score measures sound quality.

| 12-second excerpt | Repetition, before → after | Level ripple, before → after |
| --- | ---: | ---: |
| ACE · Follows | 0.168 → 0.070 | 0.231 → 0.135 |
| ACE · Certain | 0.146 → 0.046 | 0.218 → 0.116 |
| ACE · Djent | 0.040 → 0.031 | 0.159 → 0.116 |
| ACE · Jazz | 0.131 → 0.036 | 0.175 → 0.097 |
| YuE2 · Cymbals | 0.110 → 0.079 | 0.133 → 0.092 |
| YuE2 · Jazz | 0.141 → 0.070 | 0.109 → 0.114 |

Repetition fell on all six excerpts. Level ripple fell on five and rose slightly on YuE2 jazz.

On *Certain*, we also ran each stage separately. Gain correction alone reduced level ripple to 0.152 and left repetition at 0.135. Noise substitution alone reduced level ripple to 0.134 and repetition to 0.046.

Figures are mean monitor readings over each full clip. We used DeFizzle 0.1.0 on CPU with 48 kHz stereo audio, gain correction 1.5, noise substitution 4 and seed 42.

## Listening notes

- On the F in *Follows*, noise substitution sounded more natural. Gain correction alone was barely audible.
- On *Djent*, the original artifact was hard to hear. In a separate experiment, forcing noise replacement across the treble band softened drum attacks and made cymbals sound swishy.

The monitor’s 6–13 Hz flutter trace didn’t consistently track the underwater sound we heard. Musical attacks also affect it. DeFizzle has no dedicated detector for swish or crackle.
