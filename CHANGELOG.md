# Changelog

## Unreleased

- Automatic computer discovery: the board broadcasts on UDP 8788 and the daemon answers with its port, so setup needs only the Wi-Fi. The board asks again if the computer's address changes. Typing an address still works (and pins it). Serial `host auto` goes back to automatic.
- Optional modules, off by default, switched on with `modules = calendar,bambu` in the daemon config. A module screen only appears on the board while its module is on.
  - **Calendar**: date, Vietnamese lunar date, full moon and Tet countdown, weather with 2-day forecast, air quality (Open-Meteo, no key). New payload block `cal`.
  - **Printer**: Bambu Lab status over the LAN (MQTT, no Bambu account, stdlib client in `daemon/modules/mqtt_lite.py`), plus a "Print finished" / "Print failed" screen. New payload block `bm`.

- Sound: start-up sound and "agent finished" sound through the board's speaker port. Settings > Sound toggles them, serial `sound on|off|vol|test` controls the rest. Sounds are synthesised notes defined in `firmware/src/audio.cpp`, no audio files.

## 1.0.0 - 2026-11-18

First public release.

- Daemon: Claude usage (5h and 7d windows), Codex usage, CoinGecko prices, finished-turn detection, HTTP `/payload`, per-board display mode override.
- Firmware for the DIYMORE ES3C28P: Claude or AI usage screen with pace markers, Coin table, animated Splash, Finished screen, Settings (brightness, display mode), captive-portal setup with custom logo upload.
- `install.sh` (macOS launchd, Linux systemd) with `--no-start` and `--uninstall`, `flash.sh`.
