#include "net.h"
#include "settings.h"
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFi.h>
#include <WiFiUdp.h>

static Data latest;
static TaskHandle_t pollTask = nullptr;
static SemaphoreHandle_t lock;
static const uint32_t POLL_MS = 5000;

static void parse(const String &body) {
    JsonDocument doc;
    if (deserializeJson(doc, body) || doc["v"].as<int>() != 1) return;
    Data d;
    d.multi = strcmp(doc["mode"] | "claude", "multi") == 0;
    for (JsonObject c : doc["ai"].as<JsonArray>()) {
        if (d.cardCount >= 2) break;
        Card &k = d.cards[d.cardCount++];
        strlcpy(k.name, c["n"] | "?", sizeof(k.name));
        k.session = constrain(c["s"] | 0, 0, 100);
        k.weekly = constrain(c["w"] | 0, 0, 100);
        k.sessionReset = c["sr"] | -1;
        k.weeklyReset = c["wr"] | -1;
        k.off = (c["off"] | 0) != 0;
    }
    for (JsonObject c : doc["coins"].as<JsonArray>()) {
        if (d.coinCount >= 4) break;
        Coin &k = d.coins[d.coinCount++];
        strlcpy(k.sym, c["s"] | "?", sizeof(k.sym));
        k.price = c["p"] | 0.0;
        k.change24h = c["c"] | 0.0f;
    }
    JsonObjectConst c = doc["cal"].as<JsonObjectConst>();
    if (!c.isNull()) {
        Calendar &k = d.cal;
        k.has = true;
        k.lunarDay = c["ld"] | 0;
        k.lunarMonth = c["lm"] | 0;
        k.leap = (c["ll"] | 0) != 0;
        strlcpy(k.canChi, c["cc"] | "", sizeof(k.canChi));
        strlcpy(k.loc, c["loc"] | "", sizeof(k.loc));
        k.toFullMoon = c["rm"] | -1;
        k.toTet = c["tet"] | -1;
        k.aqi = c["aq"] | -1;
        JsonObjectConst w = c["wt"].as<JsonObjectConst>();
        if (!w.isNull()) {
            k.hasWeather = true;
            k.temp = w["t"] | 0;
            k.feels = w["f"] | 0;
            k.hi = w["hi"] | 0;
            k.lo = w["lo"] | 0;
            k.humidity = w["h"] | 0;
            k.rain = w["r"] | 0;
            k.icon = w["c"] | 2;
            for (JsonVariantConst day : w["d"].as<JsonArrayConst>()) {
                if (k.dayCount >= 2) break;
                k.days[k.dayCount].icon = day[0] | 2;
                k.days[k.dayCount].hi = day[1] | 0;
                k.days[k.dayCount].lo = day[2] | 0;
                k.dayCount++;
            }
        }
    }
    JsonObjectConst b = doc["bm"].as<JsonObjectConst>();
    if (!b.isNull()) {
        Printer &k = d.bm;
        k.has = true;
        k.online = b["ok"] | false;
        strlcpy(k.state, b["st"] | "", sizeof(k.state));
        strlcpy(k.name, b["name"] | "", sizeof(k.name));
        k.percent = b["pct"] | 0;
        k.minutesLeft = b["eta"] | -1;
        k.layer = b["ly"] | 0;
        k.layers = b["lt"] | 0;
        k.nozzle = b["nz"] | 0.0f;
        k.nozzleTarget = b["nzt"] | 0.0f;
        k.bed = b["bed"] | 0.0f;
        k.bedTarget = b["bedt"] | 0.0f;
    }
    d.alertId = doc["al"]["i"] | 0;
    strlcpy(d.alertKind, doc["al"]["k"] | "", sizeof(d.alertKind));
    d.localTime = doc["t"] | 0;
    d.receivedAt = millis() ? millis() : 1;
    xSemaphoreTake(lock, portMAX_DELAY);
    latest = d;
    xSemaphoreGive(lock);
}

static uint32_t pollMax = 0;

// ---- finding the computer ---------------------------------------------------
// With no address saved (auto mode) the board broadcasts "CLAWTICKER?" on UDP 8788 and the daemon
// answers "CLAWTICKER 1 <http port>"; the sender address of the answer is the computer's address.
static const uint16_t DISCOVERY_PORT = 8788;
static volatile uint32_t foundIp = 0;     // 0 = not found yet (auto mode)
static volatile uint16_t foundPort = 0;

static bool discover() {
    WiFiUDP udp;
    if (!udp.begin(DISCOVERY_PORT + 1)) return false;
    bool ok = false;
    for (int attempt = 0; attempt < 3 && !ok; attempt++) {
        udp.beginPacket(WiFi.broadcastIP(), DISCOVERY_PORT);
        udp.print("CLAWTICKER?");
        udp.endPacket();
        for (uint32_t t0 = millis(); millis() - t0 < 700 && !ok;) {
            int n = udp.parsePacket();
            if (n <= 0) { delay(20); continue; }
            char buf[40] = {0};
            udp.read(buf, min(n, (int)sizeof(buf) - 1));
            int version = 0, port = 0;
            if (sscanf(buf, "CLAWTICKER %d %d", &version, &port) == 2 && version == 1 && port > 0 && port < 65536) {
                foundPort = port;
                foundIp = (uint32_t)udp.remoteIP();
                ok = true;
            }
        }
    }
    udp.stop();
    if (ok) Serial.printf("found computer %s:%u\n", IPAddress(foundIp).toString().c_str(), foundPort);
    return ok;
}

bool net_target(String &host, uint16_t &port) {
    if (cfg.host.length()) { host = cfg.host; port = cfg.port; return true; }
    if (!foundIp) return false;
    host = IPAddress(foundIp).toString();
    port = foundPort;
    return true;
}

static bool poll_once() {
    uint32_t started = millis();
    String host;
    uint16_t port;
    if (!net_target(host, port)) return false;
    HTTPClient http;
    http.setConnectTimeout(2000);
    http.setTimeout(3000);
    String url = "http://" + host + ":" + String(port) + "/payload";
    if (cfg.display < 2) url += cfg.display ? "?display=multi" : "?display=claude";
    if (!http.begin(url)) return false;
    int code = http.GET();
    bool ok = code == 200;
    if (ok) parse(http.getString());
    else Serial.printf("poll %s -> HTTP %d (%s)\n", url.c_str(), code, HTTPClient::errorToString(code).c_str());
    http.end();
    pollMax = max(pollMax, (uint32_t)(millis() - started));
    return ok;
}

static void task(void *) {
    WiFi.mode(WIFI_STA);
    WiFi.setAutoReconnect(true);
    WiFi.setSleep(false);   // modem sleep adds latency spikes to every poll
    WiFi.begin(cfg.ssid.c_str(), cfg.pass.c_str());
    int failures = 0;
    for (;;) {
        if (WiFi.status() == WL_CONNECTED) {
            bool autoMode = cfg.host.length() == 0;
            if (autoMode && (!foundIp || failures >= 3)) {   // never found, or the computer moved: ask again
                if (discover()) failures = 0;
            }
            if (poll_once()) failures = 0;
            else if (failures < 100) failures++;
        }
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(POLL_MS));   // sleeps, or wakes early on net_poll_now()
    }
}

void net_start() {
    lock = xSemaphoreCreateMutex();
    xTaskCreatePinnedToCore(task, "net", 8192, nullptr, 1, &pollTask, 0);   // UI loop owns core 1
}

bool net_wifi_connected() { return WiFi.status() == WL_CONNECTED; }

bool net_get(Data &out) {
    xSemaphoreTake(lock, portMAX_DELAY);
    out = latest;
    xSemaphoreGive(lock);
    return out.receivedAt != 0;
}

uint32_t net_age_ms() {
    xSemaphoreTake(lock, portMAX_DELAY);
    uint32_t at = latest.receivedAt;
    xSemaphoreGive(lock);
    return at ? millis() - at : UINT32_MAX;
}

uint32_t net_poll_max_ms() { return pollMax; }

void net_poll_now() { if (pollTask) xTaskNotifyGive(pollTask); }
