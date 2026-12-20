# ch4 replay fixtures

Static byte dumps used to verify `p_ch4`'s framing **offline**, with no device access.
`p_ch4 --replay <file>` parses them through the same parser the live path uses
(chunks are regrouped at each `PCH4 hexread` marker, so chunk boundaries match
`read()` boundaries — including the carry/straddle path).

The parser is plain C with no QNX dependency, so it can also be built and replayed
on the Mac:

```sh
cc -std=c99 -o /tmp/p_ch4_host var/legacy-runs/out/gfx/p_ch4_main.c
/tmp/p_ch4_host --replay firmware/profiles/f13-us/recordings/ch4/hex-knob-20261216.out | grep -E 'summary|ROTATE'
```

| fixture | what it is | expected |
|---|---|---|
| `hex-knob-20261216.out` | verbatim `--hexall` output of `p_ch4 --seconds 12` on the unit, 2026-12-16, during a continuous knob rotation (3827 B, 177 reads) | 177/177 messages, **0 resyncs**, 16 `INPUT:ROTATE` frames (`cnt` 4F…5E, pos 32768→32772→32764→32767), 48 `0x220`-family frames tagged `STATUS:0x2xx` and never reported as input |
| `hex-two-in-one-read.out` | the doc's `D1` sample verbatim: 41 B = 19 + 22, second message has **no** `[seq][cnt]` prologue | 2 messages, 0 resyncs |
| `hex-pad-synthetic.out` | hand-built `0xC20` plen-7 frames (pad up/right/down/left/centre, knob press `1E`, hard key MENU) in our `01 02`/`06 00` header flavour, plus one `0x220` frame in the `00 00`/`00 FF` flavour and one HMI echo (`C5:00`) | masks 01/02/04/08/00 decoded in order, `KNOB_PRESS`, `HARDKEY key=0x01`, echo counted in `skipped_nonE5`, `0x220` not input |

These are byte dumps of device traffic only — no VIN, no credentials, no flash content.
