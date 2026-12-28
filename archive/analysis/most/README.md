# MOST names: functions and sound connections

- `most_decode.py [-a] recording.log`: names the messages in a `:7331` recording; phone numbers and texts are masked.
- `functions.tsv`: FBlock, proxy class, FktID, function name, from HmiMain. Made by `functions.py` (+ `fkt_lib.py`), run in a copy of `../hmimain` with `HmiMain.elf` beside it.
- `connections.txt`: the 177 sound connections, from CicHighEceUsaSecond (table at 0x9945e80). Made by `conn.py` (+ `d2.py`), run in this directory.

Findings: `docs/research/COMBOX-MOST.md`.
