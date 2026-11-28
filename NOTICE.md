# Third-party notices

- `firmware/src/fonts/inter_*.c`: bitmap fonts generated from Inter by Rasmus
  Andersson (SIL Open Font License 1.1, see `firmware/src/fonts/OFL-Inter.txt`).
- `assets/mascot/claudepix-frames.json`: ClaudePix animation library by @amaanbuilds
  (https://claudepix.vercel.app/), 20x20 pixel sprites. ClaudePix states no
  licence, so the art is included for credit only, without a redistribution
  grant, and will be replaced on request. See `assets/mascot/README.md`.
- `assets/logos/*.svg`: Claude and Codex marks from lobe-icons (MIT, see
  `assets/logos/LICENSE-lobe-icons.txt`). The marks are trademarks of Anthropic
  and OpenAI and only identify the services whose usage is displayed.
- `firmware/src/third_party/es8311/`: ES8311 codec driver from Espressif (Apache-2.0,
  see the header of `es8311.c`), with the two register accessors changed to use
  the Arduino I2C HAL.
- Libraries fetched by PlatformIO at build time, not bundled: LVGL (MIT),
  GFX Library for Arduino (BSD-3-Clause), ArduinoJson (MIT).

ClawTicker is an independent project. It is not affiliated with or endorsed by
Anthropic or OpenAI. "Claude" and "Codex" are trademarks of their owners and
are used only to name the services whose usage is displayed.
