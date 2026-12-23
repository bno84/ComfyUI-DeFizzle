# Listening and measurement results since v0.1.0

**The lowest repetition score didn't predict which repair sounded best.**
We compared v0.1.0 noise substitution with Unrepeat, a prototype that
decorrelates repeating treble without adding fresh noise. Periodic gain
correction was off for both.

## Blind listening on ACE Music Flash

One listener compared three randomized, loudness-matched choices per
eight-second passage, including untreated audio. The listener rated the
overall difference between choices separately from preference.

| Passage | Preferred | Difference | Listening notes |
| --- | --- | --- | --- |
| A Little More Certain | Noise substitution | Substantial | Cleaner S sounds and breath texture |
| Follows | Noise substitution | Substantial | |
| Djent | Untreated | Imperceptible | |
| Drum opening | Unrepeat | Marginal | Close to untreated. Noise substitution added swish. |
| Hard piano attacks | Unrepeat | Marginal | Noise substitution added swish. |

In a second blind comparison on the drums and piano, **the swish remained
with attack restoration enabled**. The listener heard a marginal difference
on piano and no discernible difference on drums.

## What contributed to noise substitution?

We isolated the two operations on four-second excerpts of both vocals,
drums and piano. The listener described subtraction alone as close to
untreated on all four. Fresh noise alone sounded close to the full repair.
The listener heard swish on piano and wobble in the breath on *Certain*
with both versions.

Using one frame instead of three to shape fresh noise reduced measured
excess treble before onsets on all four clips across 16 seeds. In a blind
retest with subtraction enabled, the listener preferred the existing
three-frame averaging on all four. Only *Follows* had a substantial
difference. Randomization placed the existing version on B every time.

## Tests against original recordings

We used one 24-second passage from each of eight recordings. Each went
through three ACE encoders paired with the Flash decoder and two YuE2
encoder/decoder combinations. These round trips measure the whole codec.

Unrepeat left less measured repetition than noise substitution in all
40 round trips. The detector's median estimate of the share of audible
treble that repeated was **38.5% untreated, 12.8% with noise substitution
and 2.1% with Unrepeat**.

On the eight original recordings, Unrepeat changed much less treble.
The median energy of the change relative to the original treble was
−51.8 dB with Unrepeat and −7.5 dB with noise substitution.

On those same originals, adding the attack restoration prototype to
**default DeFizzle** reduced excess treble energy just before attacks
on all eight passages, by a median of 1.16 dB.
