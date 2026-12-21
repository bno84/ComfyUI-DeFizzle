# DeFizzle A/B examples

Four-second excerpts, before and after DeFizzle with its default settings on
the GPU backend. Each song was repaired whole, then cut, so the clips sound as
they would in a workflow. Both files of a pair share the same level.

Download a pair and switch between them in a player that keeps the position,
or run the original through the example workflow.

| Clip | Model | Listen for | Original | Repaired | 40 ms repetition |
|---|---|---|---|---|---:|
| Follows | ACE Music Flash | Sustained S sounds in the vocal | [original](follows-original.flac) | [repaired](follows-repaired.flac) | 16.3% → 6.7% |
| A Little More Certain | ACE Music Flash | S and F sounds in the vocal | [original](certain-original.flac) | [repaired](certain-repaired.flac) | 17.3% → 5.9% |
| Djent | ACE Music Flash | Side effects: new swishing or wobble in the cymbals | [original](djent-original.flac) | [repaired](djent-repaired.flac) | 5.1% → 3.1% |
| Jazz | ACE Music Flash | Cymbal and treble texture | [original](ace-jazz-original.flac) | [repaired](ace-jazz-repaired.flac) | 13.9% → 3.7% |
| Jazz | YuE2 | Cymbal and treble texture | [original](yue2-jazz-original.flac) | [repaired](yue2-jazz-repaired.flac) | 17.2% → 8.2% |
| Cymbals | YuE2 | Crash and ride tails | [original](cymbals-original.flac) | [repaired](cymbals-repaired.flac) | 10.4% → 8.8% |

40 ms repetition is the mean absolute correlation of the 4–16 kHz band
between consecutive 40 ms frames. Lower means less repeating grain. It doesn't
measure side effects, so listen too.

## Re-rendering

`clips.json` lists the source songs and excerpt windows. When the defaults or
the processing change, render again inside a ComfyUI environment and commit
the new files:

```bash
python tools/render_examples.py --source song_00144.flac=/path/to/song_00144.flac ...
```
