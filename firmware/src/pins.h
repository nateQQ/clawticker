#pragma once
// DIYMORE ES3C28P: fixed PCB pinout (ILI9341V panel, FT6336G touch).
// Source: LCD wiki manual for the E32C28P module.
#define LCD_CS    10
#define LCD_SCLK  12
#define LCD_MOSI  11
#define LCD_DC    46
#define LCD_BL    45   // backlight MOSFET, PWM
#define TOUCH_SDA 16
#define TOUCH_SCL 15
#define TOUCH_RST 18
#define TOUCH_INT 17
#define TOUCH_ADDR 0x38
#define BOOT_BTN   0

#define SCREEN_W 320
#define SCREEN_H 240

// Audio: ES8311 codec + FM8002E power amp into the 2-pin speaker port.
// Pin table from the LCD wiki manual for the E32C28P module. The wiki labels
// IO6/IO8 from the codec's side: the ESP transmits on IO8 and receives on IO6.
#define SND_I2S_MCLK   4
#define SND_I2S_BCLK   5
#define SND_I2S_WS     7
#define SND_I2S_DOUT   8
#define SND_I2S_DIN    6
#define SND_PA_PIN     1      // amp enable, active LOW
#define SND_ES8311_ADDR 0x18
#define SND_SAMPLE_RATE 44100
