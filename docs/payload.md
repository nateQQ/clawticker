# Payload schema

The board polls `GET http://<computer>:<port>/payload` every 5 seconds. Response is JSON:

```json
{
  "v": 1,
  "mode": "multi",
  "t": 1795026149,
  "ai": [
    {"n": "Claude", "s": 45, "sr": 37, "w": 45, "wr": 6277},
    {"n": "Codex",  "s": 4,  "sr": -1, "w": 17, "wr": -1, "off": 1}
  ],
  "coins": [{"s": "BTC", "p": 64176.0, "c": -0.28}],
  "al": {"i": 3, "k": "claude"}
}
```

| Key | Meaning |
|---|---|
| `v` | Schema version, currently 1. The board ignores other versions |
| `mode` | `claude` (one card) or `multi` (two cards) |
| `t` | Local wall-clock time in seconds (UTC epoch plus the computer's UTC offset) |
| `ai[]` | At most 2 cards. `s`/`w` are percent used in the 5-hour and 7-day windows, `sr`/`wr` minutes until reset (-1 unknown), `off: 1` provider not detected |
| `coins[]` | At most 4 rows: symbol, price, 24h change in percent |
| `al` | Optional. Last finished agent turn: `i` counter (the board shows the "finished" screen when it changes), `k` = `claude` or `codex`. The board ignores the value present at boot |

## Module blocks

Added by the optional daemon modules (see [modules.md](modules.md)). A block is absent when its module is off, and the board hides the matching screen.

```json
"cal": {"ld": 21, "lm": 10, "ll": 0, "cc": "Binh Ngo", "tt": "Tieu tuyet", "rm": 24, "tet": 69,
        "loc": "HCMC", "aq": 54,
        "wt": {"t": 31, "f": 35, "hi": 31, "lo": 25, "h": 65, "r": 86, "c": 2, "d": [[4, 32, 25], [4, 33, 25]]}},
"bm": {"ok": true, "st": "RUNNING", "pct": 42, "eta": 83, "ly": 120, "lt": 340,
       "nz": 220.0, "nzt": 220, "bed": 60.2, "bedt": 60, "name": "benchy"}
```

| Block | Key | Meaning |
|---|---|---|
| `cal` | `ld` `lm` `ll` | Lunar day, month, leap-month flag |
| | `cc` `tt` | Can chi of the lunar year, current solar term (ASCII, the font has no Vietnamese accents) |
| | `rm` `tet` | Days to the next full moon (lunar 15th) and to Tet |
| | `loc` `aq` | Weather place label, US AQI |
| | `wt` | Weather: now `t`, feels like `f`, high `hi`, low `lo`, humidity `h`, rain chance `r`, icon `c` (0 clear, 1 partly cloudy, 2 cloudy, 3 fog, 4 rain, 5 storm, 6 snow), `d` next 2 days as `[icon, high, low]` |
| `bm` | `ok` | MQTT link to the printer is up |
| | `st` | `IDLE`, `PREPARE`, `RUNNING`, `PAUSE`, `FINISH`, `FAILED` |
| | `pct` `eta` | Progress percent, minutes left |
| | `ly` `lt` | Layer, total layers |
| | `nz` `nzt` `bed` `bedt` | Nozzle and bed temperature, now and target |
| | `name` | Job name |
