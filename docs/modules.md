# Optional modules

The base ClawTicker shows Claude/Codex usage, coins and the splash. Modules add screens. They are off by default and switched on in the daemon config:

```
modules = calendar,bambu
```

The config is read on every request, so adding or removing a module needs no restart (the Bambu connection settings are read once, restart after changing them). The board shows a module's screen only while the daemon sends its block, so a board never shows an empty screen for a module you did not turn on.

## calendar

| Config key | Default | Meaning |
|---|---|---|
| `calendar_lat`, `calendar_lon` | Ho Chi Minh City | Where the weather and air quality are for |
| `calendar_place` | `HCMC` | Label on the weather card (max 24 characters) |

Data: the lunar date is computed locally (Ho Ngoc Duc algorithm, UTC+7), weather and air quality come from [Open-Meteo](https://open-meteo.com) without a key and are cached for 30 minutes. If the network is down the last reading is kept for up to 3 hours, then the weather card is hidden. The board's font has no Vietnamese accents, so the can chi is written "Binh Ngo".

## bambu

Read-only status of one Bambu Lab printer, over your LAN. No Bambu account, no cloud.

1. On the printer turn on **LAN Only Mode** (X1, P1, A1: Settings > WLAN > LAN Only Mode, firmware dependent; newer firmware may ask for Developer Mode too).
2. From the printer's screen note the **IP address**, the **access code**, and the **serial number** (Settings > Device, or the sticker).
3. Put them in the config:

```
modules = bambu
bambu_ip = 192.168.1.50
bambu_serial = 01P00A000000000
bambu_access_code = 12345678
```

The access code can instead live in `~/.config/clawticker/bambu_access_code` (one line) or in the `BAMBU_ACCESS_CODE` environment variable, so the config file can be shared without it.

The daemon connects to the printer's MQTT broker (port 8883, TLS with the printer's self-signed certificate, the same trust model Bambu Studio's LAN mode uses), asks once for a full state dump and then keeps listening. It never sends print commands. If the printer is off, the screen shows the last known state as offline and reconnects every 5 seconds. Run the daemon in a terminal to see `bambu:` log lines.

When a print that was running ends, the board shows the finished screen with "Print finished" or "Print failed".

## Writing a module

A module is a file in `daemon/modules/` with `add_fields(payload, cfg)` (adds a block to the payload, never raises) and optionally `start(cfg)` (runs once, for threads or connections). Add its name to `KNOWN` in `daemon/modules/__init__.py`. The firmware needs a parser in `net.cpp` and a screen in `ui.cpp`: add a `Screen` enum entry between the existing content screens and a case in `screen_visible()`.
