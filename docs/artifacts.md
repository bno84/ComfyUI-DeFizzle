# Why an S can sound fizzy

Hold an **S** for a moment. The hiss can stay at roughly the same level while its fine detail keeps changing. Now imagine looping one tiny piece of that hiss 25 times a second. Even at the same volume, it can take on a buzzy, digital texture.

There’s a second way to spoil the sound. Keep generating fresh noise, but make its level follow the same jagged path every 40 milliseconds. You can hear a rough pulse even though the noise itself never repeats.

![Four illustrations of six 40 ms intervals. First both the outline and grain repeat, then only the outline, then only the grain, and finally neither.](grain-labels.png)

Follow the tall spike in the **outline**, then the dark patch in the **grain** underneath. In the middle two rows, one keeps coming back while the other changes. The drawing exaggerates both effects. Real recordings can repeat only partially, in a few frequency bands, for a fraction of a second.

DeFizzle tries to break up both patterns while keeping the shape of the sound. A cymbal should still hit sharply and fade away. The aim is to keep that decay intact, including its natural variation.

## What we can detect

The strongest clue is **the same fine detail returning at the same delay across a broad range of frequencies**. At 48 kHz, 40 ms is 1,920 samples. We’ve heard and measured this pattern in ACE Music Flash and YuE2 clips, particularly on consonants and cymbals. The timing gives us something specific to test. It doesn't tell us on its own whether the sound bothers a listener.

| What to listen for | What DeFizzle checks | How much to trust it |
| --- | --- | --- |
| A sustained F or S sounds like a short loop | Similarity of the treble waveform 40 ms apart | A useful clue on broadband hiss. A pitched note can also line up, and a short burst may end before a repeat is visible. |
| A rough pulse underneath changing noise | Whether peaks and dips in band power keep landing at the same positions in successive 40 ms intervals | Useful when the pattern persists. A musical rhythm or regularly spaced attacks can contribute. A short passage gives the estimator less context. |
| A cymbal tail wavers or sounds underwater | The monitor tracks level fluctuations at 6–13 Hz | A warning to listen. Musical attacks can raise this trace, and a shifting noise texture can slip past it even at a steady overall level. |
| Crackle in the background | No dedicated detector | Some clicks coincide with the repeating pattern. We haven’t established that the same repair handles isolated clicks or diffuse crackle. |

We have no calibrated threshold for audible damage, or measured false-positive and miss rates on a representative collection of clean and damaged music. The examples below show how the measurements respond on selected clips. They cannot establish how often a repair will improve a new song.

## What triggers each repair

**Periodic gain correction** works on the outline. It looks for recurring level changes in overlapping frequency bands, using neighboring 240 ms blocks to predict the pattern in each block. It compares harmonics of 25 Hz from 75 to 1,200 Hz with nearby frequencies between those harmonics. Less convincing predictions get smaller corrections. This runs continuously, even where the waveform never repeats. It leaves the 25 and 50 Hz components out of the estimate.

**Noise substitution** works on the grain after gain correction. It compares audio at 40, 80 and 120 ms delays. The longer delays can reinforce a 40 ms match. They cannot trigger substitution on their own. Broad agreement across frequencies increases the effect. Narrow tones, attacks and very quiet regions get less treatment. These safeguards can still let musical detail through to the repair.

The processor subtracts some predictable treble and mixes in fresh noise shaped by the local spectrum and stereo relationship. It fades in from 3.5 to 5.1 kHz and out from 17 to 19 kHz. Once a region reaches full replacement, increasing strength mostly extends treatment into other regions. This is why a change from 4 to 32 can be surprisingly subtle.

## What changed in listening tests

On the **F** in *Follows*, noise substitution made the clearest audible improvement. Gain correction alone was subtle. On dense *Djent*, the original problem was already hard to hear. The useful test there was whether the kick kept its attack and the cymbals still sounded metallic.

Deliberately bypassing the detector and replacing the entire treble band introduced swish. Averaging the replacement noise over a longer time softened hits until cymbals sounded like shakers. An experimental gain strength of 4 also introduced wobble and an apparent change in tone on *Djent*. The current controls limit gain correction to 2.

### Two measurements on the same passage

Here’s what the four combinations in the illustration look like on a 12-second ACE Music Flash vocal excerpt, *Certain*. Each number is the mean of one monitor trace. Both scores are unitless. Smaller values indicate less of the measured pattern.

| Processing | 40 ms repetition | Periodic gain fluctuation |
| --- | ---: | ---: |
| Original | 0.146 | 0.218 |
| Noise substitution alone | 0.046 | 0.134 |
| Periodic gain correction alone | 0.135 | 0.152 |
| Both | 0.046 | 0.116 |

Gain correction reduced the ripple while leaving most waveform repetition in place. Noise substitution reduced both. The illustration separates the two problems more neatly than the processing does.

### How well does that generalize?

| Passage | 40 ms repetition, original → repaired | Periodic gain fluctuation, original → repaired |
| --- | ---: | ---: |
| ACE · Follows | 0.168 → 0.070 | 0.231 → 0.135 |
| ACE · Djent | 0.040 → 0.031 | 0.159 → 0.116 |
| ACE · Jazz | 0.131 → 0.036 | 0.175 → 0.097 |
| YuE2 · Cymbals | 0.110 → 0.079 | 0.133 → 0.092 |
| YuE2 · Jazz | 0.141 → 0.070 | 0.109 → 0.114 |

On YuE2 jazz, repetition roughly halved while the ripple score rose slightly. On *Djent*, there was little repetition to remove in the first place. **A lower score can also come from losing detail you wanted to keep.**

Measurements used DeFizzle 0.1.0 on CPU, seed 42, gain correction 1.5 and noise substitution 4, with individual stages set to zero for the comparisons above. Each excerpt was processed as a separate 12-second stereo clip at 48 kHz. The averages cover all 300 monitor steps, including quiet passages. Different clip boundaries can change the estimates.

## How to decide whether to keep a repair

1. **Loop a few seconds** in [DeFizzle Monitor](../README.md#defizzle-monitor). Include the sound leading into a consonant or the attack and tail of a cymbal. Switch between original (**O**) and repaired (**R**) without moving the playhead.
2. **Check the first two traces separately.** The top trace compares adjacent 40 ms chunks of 4–16 kHz audio using absolute correlation. The next tracks recurring power variations over about a second. A brief event can affect several neighboring points.
3. **Check what actually ran.** Repeat evidence summarizes the broadband match going into substitution. Noise mix averages the squared noise coefficient across frequency bins, including quiet ones. A high value can be barely audible. Both traces read zero when substitution is off. Neither controls periodic gain correction.
4. **Listen to the difference with D.** You hear the amplified original minus the repair, including any newly synthesized noise. If you recognize a drum attack or a distinct vocal sound, switch back to the mix and check whether it lost definition.
5. **Isolate the stages.** For softened attacks or swishing tails, lower noise substitution first. For wobble or a change in tone, lower periodic gain correction. Set either to zero and rerun. Keep the original if you prefer it.
