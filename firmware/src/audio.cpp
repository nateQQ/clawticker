#include "audio.h"
#include <ESP_I2S.h>
#include <math.h>
#include "pins.h"
#include "settings.h"
#include "third_party/es8311/es8311.h"

namespace {

struct Note { uint16_t hz, ms, gap_ms; };
struct Melody { const Note *notes; uint8_t count; uint16_t decay_ms; };

// Edit these tables to change the sounds. A note is a frequency, how long it
// rings and the silence after it; decay_ms is how fast every note fades.
const Note BOOT_NOTES[] = {{1047, 110, 0}, {1319, 110, 0}, {1568, 240, 0}};   // rising C-E-G
const Note DONE_NOTES[] = {{1319, 150, 90}, {1319, 240, 0}};                  // two taps
const Melody BOOT_MELODY = {BOOT_NOTES, 3, 160};
const Melody DONE_MELODY = {DONE_NOTES, 2, 200};

I2SClass i2s;
es8311_handle_t codec = nullptr;
bool ready = false;
volatile bool busy = false;
const Melody *pending = nullptr;
uint16_t pendingToneHz = 0;

void amp(bool on) { digitalWrite(SND_PA_PIN, on ? LOW : HIGH); }

// Writes silence so the amp never sees a bare line between sounds.
void write_pcm(const int16_t *stereo, size_t frames) { i2s.write((const uint8_t *)stereo, frames * 4); }

void render_note(const Note &n, uint16_t decayMs) {
    const int FRAMES = 256;
    static int16_t buf[FRAMES * 2];
    const float fs = SND_SAMPLE_RATE;
    const uint32_t total = (uint32_t)(fs * n.ms / 1000.0f);
    const uint32_t attack = (uint32_t)(fs * 0.005f);   // 5 ms ramp, a hard start clicks
    const float step = 2.0f * (float)M_PI * n.hz / fs;
    const float tau = decayMs / 1000.0f;
    float phase = 0;
    for (uint32_t done = 0; done < total;) {
        int count = min<uint32_t>(FRAMES, total - done);
        for (int i = 0; i < count; i++, done++) {
            float env = expf(-(done / fs) / tau);
            if (done < attack) env *= (float)done / attack;
            // fundamental plus two quieter overtones: a struck-bell tone, not a bare beep
            float v = sinf(phase) + 0.35f * sinf(2 * phase) + 0.15f * sinf(3 * phase);
            int16_t s = (int16_t)(v / 1.5f * env * 15000.0f);
            buf[i * 2] = buf[i * 2 + 1] = s;
            phase += step;
            if (phase > 2.0f * (float)M_PI) phase -= 2.0f * (float)M_PI;
        }
        write_pcm(buf, count);
    }
    if (n.gap_ms) {
        memset(buf, 0, sizeof(buf));
        for (uint32_t left = (uint32_t)(fs * n.gap_ms / 1000.0f); left;) {
            uint32_t chunk = min<uint32_t>(FRAMES, left);
            write_pcm(buf, chunk);
            left -= chunk;
        }
    }
}

void play_task(void *) {
    amp(true);
    delay(8);   // let the amp settle before the first sample
    if (pendingToneHz) {
        render_note({pendingToneHz, 1000, 0}, 5000);
    } else if (pending) {
        for (uint8_t i = 0; i < pending->count; i++) render_note(pending->notes[i], pending->decay_ms);
    }
    delay(20);
    amp(false);
    busy = false;
    vTaskDelete(nullptr);
}

// Non-blocking; dropped if something is already sounding.
void start(const Melody *m, uint16_t toneHz) {
    if (!ready || busy) return;
    busy = true;
    pending = m;
    pendingToneHz = toneHz;
    if (xTaskCreatePinnedToCore(play_task, "audio", 4096, nullptr, 1, nullptr, 0) != pdPASS) busy = false;
}

}   // namespace

void audio_init() {
    pinMode(SND_PA_PIN, OUTPUT);
    amp(false);
    i2s.setPins(SND_I2S_BCLK, SND_I2S_WS, SND_I2S_DOUT, SND_I2S_DIN, SND_I2S_MCLK);
    if (!i2s.begin(I2S_MODE_STD, SND_SAMPLE_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO, I2S_STD_SLOT_BOTH)) {
        Serial.println("audio: I2S init failed");
        return;
    }
    codec = es8311_create(0, SND_ES8311_ADDR);   // I2C port 0, shared with the touch controller
    const es8311_clock_config_t clk = {false, false, true, SND_SAMPLE_RATE * 256, SND_SAMPLE_RATE};
    if (!codec || es8311_init(codec, &clk, ES8311_RESOLUTION_16, ES8311_RESOLUTION_16) != ESP_OK) {
        Serial.println("audio: codec did not answer on I2C 0x18");
        return;
    }
    es8311_sample_frequency_config(codec, clk.mclk_frequency, clk.sample_frequency);
    es8311_microphone_config(codec, false);
    es8311_voice_volume_set(codec, cfg.volume, NULL);
    es8311_voice_mute(codec, false);
    ready = true;
}

void audio_boot() { if (cfg.sound) start(&BOOT_MELODY, 0); }
void audio_done() { if (cfg.sound) start(&DONE_MELODY, 0); }

bool audio_test(const char *name) {
    if (!ready) return false;
    if (strcmp(name, "tone") == 0) start(nullptr, 1000);
    else if (strcmp(name, "boot") == 0) start(&BOOT_MELODY, 0);
    else start(&DONE_MELODY, 0);
    return true;
}

void audio_set_volume(uint8_t v) {
    cfg.volume = min<uint8_t>(v, 100);
    settings_save();
    if (ready) es8311_voice_volume_set(codec, cfg.volume, NULL);
}
