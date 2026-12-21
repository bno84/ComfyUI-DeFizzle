# DeFizzle A/B examples

Four-second excerpts, before and after DeFizzle with its default settings on
the GPU backend. Each song was repaired whole, then cut, so the clips sound as
they would in a workflow. Both files of a pair share the same level.

Each video plays the FLAC excerpt unchanged over its spectrogram. GitHub starts
the players muted, so unmute them. For a closer
comparison, download a pair and switch between them in a player that keeps
the position.

## Follows · ACE Music Flash

Listen for: sustained S sounds in the vocal.

Original

https://github.com/user-attachments/assets/11f14d8b-91b1-489d-84c7-ab52ac05778d

Repaired

https://github.com/user-attachments/assets/7c7c2a79-51c2-40b2-b855-9d2d4abf21fb

## A Little More Certain · ACE Music Flash

Listen for: S and F sounds in the vocal.

Original

https://github.com/user-attachments/assets/e2d15c36-12a4-4754-91d6-33fcc7d7e1bf

Repaired

https://github.com/user-attachments/assets/674bfdde-13ae-4568-bca4-51afe63391f9

## Djent · ACE Music Flash

Listen for side effects: new swishing or wobble in the cymbals.

Original

https://github.com/user-attachments/assets/6426246b-5e65-45af-8d21-eeed7a12cba5

Repaired

https://github.com/user-attachments/assets/a93eff72-0e74-4e58-b3e5-8b754eb6b109

## Jazz · ACE Music Flash

Listen for: cymbal and treble texture.

Original

https://github.com/user-attachments/assets/709114c2-cc42-4600-b6b8-4baad35a4a70

Repaired

https://github.com/user-attachments/assets/6e1f624b-2b50-4ec9-8738-9d1513e2fc47

## Jazz · YuE2

Listen for: cymbal and treble texture.

Original

https://github.com/user-attachments/assets/77969306-88da-47bf-90c9-727d9414eb49

Repaired

https://github.com/user-attachments/assets/22d8102b-a2c5-4009-b55b-5325493ae967

## Cymbals · YuE2

Listen for: crash and ride tails.

Original

https://github.com/user-attachments/assets/94ece4de-1d3b-40d7-ad98-77fcfe3d02df

Repaired

https://github.com/user-attachments/assets/d35ad257-cf6a-4c0a-b83b-8786d347dff9

## Downloads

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
