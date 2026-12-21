# DeFizzle

Two ComfyUI nodes for investigating and reducing repeating treble textures in generated music. Designed around the 40 ms decoder period heard in ACE Music Flash and YuE2. Try it on sustained S and F sounds or cymbals. Listen for softened attacks and swishing tails before keeping a repair.

[Repeating noise and level fluctuations in ACE Music Flash and YuE2](docs/repeating-noise-and-level-fluctuations.md) covers the noise experiment, independent measurements and the AAC research behind noise substitution.

## Install

Place this repository under ComfyUI's custom_nodes, install requirements.txt in the ComfyUI environment, restart ComfyUI and refresh the browser. Uses the existing PyTorch installation. No model downloads.

## Example workflow

Open [DeFizzle – Basic Audio](example_workflows/DeFizzle%20-%20Basic%20Audio.json) in ComfyUI. Choose a 48 kHz mono or stereo file in **Load Audio** and run the workflow. The monitor receives the original audio, repaired audio and diagnostics.

## DeFizzle

Connect 48 kHz mono or stereo AUDIO. Find both nodes under **audio / DeFizzle**.

All three controls range from 0 to 1.

1. **Periodic correction mix** (default 1) blends dry audio with the estimated correction for repeating 40 ms level fluctuations. At 0.5 the two signals contribute equally. At 1 the full estimate is applied. This stage runs on CPU before substitution and skips clips shorter than 480 ms.
2. **Noise substitution amount** (default 1) sets the maximum noise power fraction in a fully targeted time-frequency bin and scales removal of the predicted repeat. At 0 this stage is bypassed. At 0.5 even a fully targeted bin gets at most half noise power in the spectral mix. Substitution skips clips shorter than 140 ms.
3. **Noise substitution sensitivity** (default 0.5) controls how much weaker matches contribute. At 0 the strongest matches still trigger repair. At 1 the repair reaches more of the treble. Listen for changes to cymbal tails as sensitivity increases.

Substitution uses 40, 80 and 120 ms matches, with protection for attacks and narrow tonal peaks. Seeded noise follows the local spectrum and stereo correlation. The effect fades in from 3.5 to 5.1 kHz and out from 17 to 19 kHz.

GPU is the default and uses CUDA or ROCm for noise substitution. Select CPU on systems without either backend. Change the seed for a different noise realization. The repaired output scales down if necessary to avoid clipping.

### Earlier workflows

Saved widget values are converted approximately. The previous 1.5× gain and 4× substitution defaults load as 1, 1 and 0.5. Gain overcompensation is no longer available. Review any linked controls. For API workflows, use 0–1 values for `periodic_gain_correction` and `noise_substitution` and supply `noise_substitution_sensitivity`.

## DeFizzle Monitor

For comparison, connect **original**, **repaired** and **diagnostics** directly to their matching sockets. The diagnostics contain measurements only. The comparison writes two temporary 16-bit WAV previews per batch item. The graph's audio retains floating-point precision.

Bypass DeFizzle and run the workflow again, or connect 48 kHz audio directly to **original**. When either optional input is missing, the monitor plays the original and measures repetition, periodic gain fluctuation and both types of flutter. It writes one temporary WAV per clip. Re-enable DeFizzle and run again to restore comparison.

Click the chart to seek or drag to loop a passage. The footer shows the selected range and its duration. **Reset loop** restores the full track. Volume and mute affect playback only.

With the player focused, **Space** plays or pauses, **Home** returns to the loop start, and **← / →** skip one second within the loop. Use **O** for Original, **R** for Repaired and **D** for Difference. Difference plays original minus repaired at the gain shown on the button. Press **D** again to return to the previous track.

### Reading the charts

**Change** shows repaired minus original for each measurement in 40 ms steps. Teal below zero means a decrease. Orange above zero means an increase. **Fit clip** scales each row to its largest absolute change and shows the range next to the label. Turn it off to compare clips on fixed scales. **Both traces** overlays the original (pink) and repaired (teal) values. Hover to inspect an interval.

- **Repair targets** show 40 ms repetition and periodic gain fluctuation in the 4–16 kHz band. Lower values generally indicate less repetition or modulation. The gain measurement covers harmonics of 25 Hz from 75 to 1200 Hz.
- **Potential side effects** show 6–13 Hz flutter in treble level and spectral balance. Stronger repair can reduce repetition while making a cymbal tail less steady. Listen where flutter increases. Musical dynamics and changes in timbre also register.
- **Repair activity** shows broadband repeat evidence and the average squared noise mixing coefficient. These stay on their original scales in both views and read zero when substitution is bypassed.

**Spectral flutter** measures the balance between six treble bands during decays detected in the original. Gaps indicate no qualifying decay. The loop readout shows the change in RMS flutter in dB, or original → repaired in **Both traces**, alongside the duration sampled. Short selections can contain very little usable audio.
