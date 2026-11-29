#pragma once
#include <Arduino.h>

// Parsed /payload from the daemon (schema: docs/payload.md).
struct Card {
    char name[12] = "";
    uint8_t session = 0, weekly = 0;      // percent used
    int16_t sessionReset = -1, weeklyReset = -1;   // minutes, -1 = unknown
    bool off = false;                     // provider not detected on the computer
};

struct Coin {
    char sym[8] = "";
    double price = 0;
    float change24h = 0;
};

// Calendar module block ("cal"), present only when the daemon has the module on.
struct WxDay { int8_t icon = 2; int16_t hi = 0, lo = 0; };
struct Calendar {
    bool has = false;
    uint8_t lunarDay = 0, lunarMonth = 0;
    bool leap = false;
    char canChi[14] = "", loc[24] = "";
    int16_t toFullMoon = -1, toTet = -1, aqi = -1;   // days, days, US AQI (-1 = unknown)
    bool hasWeather = false;
    int16_t temp = 0, feels = 0, hi = 0, lo = 0, humidity = 0, rain = 0;
    int8_t icon = 2;                                  // 0 clear 1 partly 2 cloudy 3 fog 4 rain 5 storm 6 snow
    WxDay days[2];
    uint8_t dayCount = 0;
};

// Bambu module block ("bm"), present only once the printer has reported.
struct Printer {
    bool has = false, online = false;
    char state[10] = "";                              // IDLE PREPARE RUNNING PAUSE FINISH FAILED
    char name[26] = "";
    int16_t percent = 0, minutesLeft = -1, layer = 0, layers = 0;
    float nozzle = 0, nozzleTarget = 0, bed = 0, bedTarget = 0;
};

struct Data {
    bool multi = false;
    uint8_t cardCount = 0;
    Card cards[2];
    uint8_t coinCount = 0;
    Coin coins[4];
    uint32_t localTime = 0;       // seconds of local wall-clock at receivedAt
    uint16_t alertId = 0;         // bumps each time an agent turn finishes
    char alertKind[8] = "";       // "claude" or "codex"
    Calendar cal;
    Printer bm;
    uint32_t receivedAt = 0;      // millis() of last good poll, 0 = never
};
