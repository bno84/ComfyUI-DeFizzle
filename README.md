# DeFizzle

Two ComfyUI nodes for investigating and reducing repeating treble textures in generated music. Designed around the 40 ms decoder period heard in ACE Music Flash and YuE2. Try it on sustained S and F sounds or cymbals. Listen for softened attacks and swishing tails before keeping a repair.

[Repeating noise and level fluctuations in ACE Music Flash and YuE2](docs/repeating-noise-and-level-fluctuations.md) covers the noise experiment, independent measurements and the AAC research behind noise substitution.

## Install

Place this repository under ComfyUI's custom_nodes, install requirements.txt in the ComfyUI environment, restart ComfyUI and refresh the browser. Uses the existing PyTorch installation. No model downloads.

## Example workflow

Open [DeFizzle – Basic Audio](example_workflows/DeFizzle%20-%20Basic%20Audio.json) in ComfyUI. Choose a 48 kHz mono or stereo file in **Load Audio** and run the workflow. The monitor receives the original audio, repaired audio and diagnostics.

## DeFizzle

Connect 48 kHz mono or stereo AUDIO. Find both nodes under **audio / DeFizzle**. Each control can be set to zero to bypass that stage.

1. **Periodic gain correction** (default 1.5, up to 2) estimates repeating level variations across overlapping frequency bands. It adjusts gain in each band before noise substitution. Uses CPU and skips clips shorter than 480 ms.
2. **Noise substitution** (default 4, up to 32) detects waveform repetition at 40, 80 and 120 ms. It subtracts predictable treble and mixes in seeded noise shaped by local spectral power and stereo correlation. Higher values affect more regions. The treatment fades in from 3.5 to 5.1 kHz and out from 17 to 19 kHz. Skips clips shorter than 140 ms.

Noise substitution controls strength. The broadband and local repetition thresholds are both zero. Weak matches still get less noise, and the repair backs off around attacks and narrow tonal peaks.

GPU is the default and uses CUDA or ROCm for noise substitution. Select CPU on systems without either backend. Change the seed for a different noise realization. The repaired output scales down if necessary to avoid clipping.

## DeFizzle Monitor

Connect **original**, **repaired** and **diagnostics** directly to their matching sockets. The diagnostics contain measurements only. The monitor writes two temporary 16-bit WAV previews per batch item. The graph's audio retains floating-point precision.

Click the chart to seek or drag to loop a passage. The footer shows the selected range and its duration. **Reset loop** restores the full track. Volume and mute affect playback only.

With the player focused, **Space** plays or pauses, **Home** returns to the loop start, and **← / →** skip one second within the loop. Use **O** for Original, **R** for Repaired and **D** for Difference. Difference plays original minus repaired at the gain shown on the button. Press **D** again to return to the previous track.

The upper four plots compare original (pink) and repaired (teal) treble at 4–16 kHz. The first three show absolute 40 ms correlation, power modulation at 75–1200 Hz harmonics of 25 Hz, and 6–13 Hz level flutter. Flutter includes genuine musical dynamics. A lower score alone does not establish better sound.

**Spectral flutter** measures how the balance between six treble bands varies at 6–13 Hz during decays. Both traces use decay windows detected in the original. Gaps indicate no qualifying decay. The readout shows original → repaired in dB RMS and the total duration sampled within the loop, rounded to the chart’s 40 ms bins. A rise can flag swishing cymbal tails, though natural changes in timbre also register. Short selections can contain very little usable audio.

The bottom two plots show broadband repeat evidence and average squared noise mixing coefficient from the substitution stage. Both are zero when bypassed. All plots use 40 ms steps.
