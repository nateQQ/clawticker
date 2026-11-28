#pragma once
#include <Arduino.h>

// Short synthesised sounds through the board's ES8311 codec and speaker port.
// Everything is inert (silent, no errors) if the codec does not answer, e.g.
// when no speaker is attached or the I2C bus is not up yet.

void audio_init();                 // call after Wire is running (hw_init)
void audio_boot();                 // start-up melody, if sound is on
void audio_done();                 // "agent finished" melody, if sound is on
bool audio_test(const char *name); // `sound test [boot|done|tone]`, ignores the on/off setting
void audio_set_volume(uint8_t v);  // 0..100, also saved
