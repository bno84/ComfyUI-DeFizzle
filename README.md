<!--
Describe the pack as it is now: key features, usage and caveats.
This is not a changelog. Replace outdated text instead of appending to it.
-->

# DeFizzle for ComfyUI

Reduce the repeating, "quantized" fizz that ACE Music Flash and YuE2 leave on
S and F sounds and cymbals. DeFizzle reduces repeats every 40 ms with shaped noise or
by decorrelating neighbouring frames. It also evens out the matching
40 ms level fluctuations. DeFizzle Monitor lets you audition the result and
see what changed.

![DeFizzle and DeFizzle Monitor in the example workflow](docs/workflow-screenshot.png)

Both nodes are **experimental**. Controls, defaults and measurements may still
change between releases, and saved workflows may need their values re-entered.

Accepts 48 kHz mono or stereo audio only. Resample other rates first. Listen
for softened attacks and swishing cymbal tails before keeping a repair.

[Repeating noise and level fluctuations in ACE Music Flash and YuE2](docs/repeating-noise-and-level-fluctuations.md)
covers the noise experiment, independent measurements and the AAC research
behind noise substitution.
See also [listening and measurement results since v0.1.0](docs/findings-after-v0.1.0.md).

## A/B example

A Little More Certain, from ACE Music Flash, before and after DeFizzle with
the v0.1.0 defaults. Listen for the S and F sounds in the vocal.

Original

https://github.com/user-attachments/assets/e2d15c36-12a4-4754-91d6-33fcc7d7e1bf

Repaired

https://github.com/user-attachments/assets/674bfdde-13ae-4568-bca4-51afe63391f9

[Hear all six examples](docs/examples/README.md), including cymbals, jazz and
a clip that shows side effects.

## Install

- **ComfyUI-Manager:** search for _DeFizzle_ (`comfyui-defizzle`).
- **comfy-cli:** `comfy node install comfyui-defizzle`.

Requires ComfyUI **0.38.0+**. Uses ComfyUI's PyTorch, plus NumPy and SciPy.
No model downloads.

## Example workflow

Open **DeFizzle - Basic Audio** under **ComfyUI-DeFizzle** in the template
browser. Choose a 48 kHz file in **Load Audio** and run the workflow. The
monitor receives the original audio, repaired audio and diagnostics.

## DeFizzle

Find both nodes under **audio / DeFizzle**.

1. **Repeat repair mode** selects **Noise substitution** (default) or **Unrepeat**.
2. **Repeat repair amount** (default 1) scales the estimated correlations in Unrepeat. In noise substitution it sets the maximum noise power fraction in a fully targeted time-frequency bin and scales removal of the predicted repeat. At 0 this stage is bypassed. At 0.5 even a fully targeted bin gets at most half noise power in the spectral mix. Both modes skip clips shorter than 140 ms.
3. **Noise substitution sensitivity** (default 0.5) controls how much weaker matches contribute in noise substitution only. At 0 the strongest matches still trigger repair. At 1 the repair reaches more of the treble. Listen for changes to cymbal tails as sensitivity increases.
4. **Restore attacks** (on by default) is mainly for Noise substitution. It blends back short bursts of the original treble where repair softened an attack. It also trims excess treble just before hits. Try it on softened drums or piano. It did not eliminate swishing tails in our listening tests. With both repairs at zero it has no effect.
5. **Periodic gain correction** (off by default) reduces repeating 40 ms level fluctuations before repeat repair. Try it if you hear a regular pulse. It skips clips shorter than 480 ms. Saved workflows retain their mix, shown as a percentage for partial correction. A linked FLOAT or the API input `periodic_gain_correction` accepts 0 (off) through 1 (full correction).

Substitution uses 40, 80 and 120 ms matches, with protection for attacks and narrow tonal peaks. Seeded noise follows the local spectrum and stereo correlation. The effect fades in from 3.5 to 5.1 kHz and out from 17 to 19 kHz.

Unrepeat compares matches at multiples of 40 ms against nearby offsets to estimate which repeats stand out across the song. It mixes in inverted neighbours, then adjusts local level, stereo balance and correlation. It runs twice, recalibrating after the first pass. It adds no noise and ignores sensitivity and seed. Both modes use the same treble fades. Unrepeat takes longer and can change intentional repeats. Check sustained notes and stereo placement.

Existing API prompts can omit `mode`. Prompts that omit `restore_attacks` keep restoration off for compatibility. The amount input keeps the name `noise_substitution` for both modes. Set it and periodic correction to zero for an exact bypass.

**Backend** selects the device for all stages. GPU is the default and uses CUDA or ROCm. Select CPU on systems without either backend. Change the seed for a different noise realization. The repaired output scales down if necessary to avoid clipping.

## DeFizzle Monitor

For comparison, connect **original**, **repaired** and **diagnostics** directly to their matching sockets. The diagnostics contain measurements only. The comparison writes two temporary 16-bit WAV previews per batch item. The graph's audio retains floating-point precision.

Bypass DeFizzle and run the workflow again, or connect 48 kHz audio directly to **original**. When either optional input is missing, the monitor plays the original and measures repetition, periodic gain fluctuation and both types of flutter. It writes one temporary WAV per clip. Re-enable DeFizzle and run again to restore comparison.

Click the chart to seek or drag to loop a passage. The footer shows the selected range and its duration. **Reset loop** restores the full track. Volume and mute affect playback only.

With the player focused, **Space** plays or pauses, **Home** returns to the loop start, and **← / →** skip one second within the loop. Use **O** for Original, **R** for Repaired and **D** for Difference. Difference plays original minus repaired at the gain shown on the button. Press **D** again to return to the previous track.

### Analysis graphs

Turn on **Measure clip** and run the workflow. **Analysis** shows six measurements on the playback timeline. Switch to **Diagnostics** for the earlier charts and repair activity. Switching keeps the loop and playhead. Measurement is optional and off by default. It uses the repair device for the spectral calculations and CPU for attack detection. Original-only audio uses CPU. The first GPU run at a new clip length can take longer while FFT plans initialize.

- Hover for the local reading at each 40 ms interval. Change shows repaired minus original, in percentage points (pp) or dB. Both traces shows the original and repaired values. Attack markers always show changes at the original onsets.
- Drag to loop. **Loop mean** averages the available plotted values in the selection. Gaps are excluded. For attacks, only bins with an onset count. These local means need not equal the full-clip scores.
- Expand **Full clip** for the study scores, independent of the loop. Paired values show original → repaired. A dash means unavailable. Mono audio has no stereo measurement, and original-only audio has no attack comparisons.

- **Repeating share** estimates how much audible treble repeats. It needs at least 140 ms of audio and detectable treble.
- **Multi-lag repetition** compares correlation at 40, 80 and 120 ms with nearby lags. Zero is the target. Negative values can indicate overcorrection.
- **Steady ripple** measures persistent 40 ms level patterns. The graph uses overlapping windows up to 2.64 seconds long, updated every 240 ms. The full score uses windows up to 7.92 seconds. Both need at least 1.2 seconds. Values near zero can fluctuate either side of zero.
- **Attack level Δ** is the median change in treble around attacks. Negative means softer. **Pre-attack noise** is the mean positive excess in the 11 ms ending 4 ms before each attack. The full scores require three detected attacks. Individual markers still appear for fewer attacks.
- **Stereo wobble** measures how much the treble balance between channels moves within 300 ms. It needs stereo audio. Compare it with the original because the music itself can move.

For clips longer than 24 seconds, multi-lag repetition, steady ripple and stereo wobble are averaged over roughly equal sections of up to 24 seconds to limit memory use. These scores describe signal changes. Listen before deciding which repair to keep.

### Diagnostics graphs

**Change** shows repaired minus original for each measurement in 40 ms steps. Teal below zero means a decrease. Orange above zero means an increase. **Fit clip** scales each row to its largest absolute change and shows the range next to the label. Turn it off to compare clips on fixed scales. **Both traces** overlays the original (pink) and repaired (teal) values. Hover to inspect an interval.

- **Repair targets** show 40 ms repetition and periodic gain fluctuation in the 4–16 kHz band. Lower values generally indicate less repetition or modulation. The gain measurement covers harmonics of 25 Hz from 75 to 1200 Hz.
- **Potential side effects** show 6–13 Hz flutter in treble level and spectral balance. Stronger repair can reduce repetition while making a cymbal tail less steady. Listen where flutter increases. Musical dynamics and changes in timbre also register.
- **Repair activity** shows broadband repeat evidence and the average squared noise mixing coefficient. In Unrepeat, **Active bands** shows the fraction of 400 Hz bands from 4 to 18 kHz mixed with neighbours on the first pass. Even a tiny adjustment counts. Unrepeat adds no noise, so the monitor hides Noise mix in this mode. Activity traces keep their original scales in both views.

**Spectral flutter** measures the balance between six treble bands during decays detected in the original. Gaps indicate no qualifying decay. The loop readout shows the change in RMS flutter in dB, or original → repaired in **Both traces**, alongside the duration sampled. Short selections can contain very little usable audio.
