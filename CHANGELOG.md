# Changelog

## Unreleased

- Sound: start-up sound and "agent finished" sound through the board's speaker port. Settings > Sound toggles them, serial `sound on|off|vol|test` controls the rest. Sounds are synthesised notes defined in `firmware/src/audio.cpp`, no audio files.

## 1.0.0 - 2026-11-18

First public release.

- Daemon: Claude usage (5h and 7d windows), Codex usage, CoinGecko prices, finished-turn detection, HTTP `/payload`, per-board display mode override.
- Firmware for the DIYMORE ES3C28P: Claude or AI usage screen with pace markers, Coin table, animated Splash, Finished screen, Settings (brightness, display mode), captive-portal setup with custom logo upload.
- `install.sh` (macOS launchd, Linux systemd) with `--no-start` and `--uninstall`, `flash.sh`.
