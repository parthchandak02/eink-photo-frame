// Photo frame: XIAO ePaper Display Board EE02 + 13.3" Spectra 6.
// Wake -> fetch a pre-dithered 960000-byte panel buffer over HTTPS from the server
// (SERVER_URL, behind a Cloudflare tunnel; every request carries the X-Frame-Key header)
// -> refresh -> deep sleep for the duration the server asks for.
// Buttons (active low, wake from deep sleep): refresh = GPIO2, previous = GPIO3, next = GPIO5.
// OTA: when the server offers newer firmware (X-Firmware header), it is downloaded into the spare
// app slot and booted. The new image stays on probation until it reaches the server once;
// otherwise the bootloader rolls back to the previous slot on the next boot.

#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <HTTPUpdate.h>
#include <esp_ota_ops.h>
#include <driver/gpio.h>
#include <esp_sleep.h>
#include "TFT_eSPI.h"
#include "config.h"
#include "certs.h"

#if !defined(SERVER_URL) || !defined(FRAME_KEY)
#error "config.h needs SERVER_URL and FRAME_KEY (see config.h.example)"
#endif

#if !defined(T133A01_DRIVER) || TFT_WIDTH != 1200 || TFT_HEIGHT != 1600 || TFT_ENABLE != 43
#error "Wrong Seeed_GFX setup: driver.h must select BOARD_SCREEN_COMBO 510 with the EE02 board"
#endif

#define FW_VERSION "0.5.0"

#define PIN_BTN_REFRESH 2
#define PIN_BTN_PREV    3
#define PIN_BTN_NEXT    5
#define PIN_BAT_ADC     1
#define PIN_ADC_EN      6
#define PIN_PANEL_PWR   43

#define FRAME_BYTES   (1200UL * 1600UL / 2UL)
#define WIFI_TIMEOUT_MS 20000
#define HTTP_TIMEOUT_MS 30000
#define TLS_HANDSHAKE_S 15
#define DEFAULT_SLEEP_S (3UL * 60UL * 60UL)
#define RETRY_SLEEP_S   (30UL * 60UL)
#define MAX_SLEEP_S     (36UL * 60UL * 60UL)
#define CRITICAL_MV     3300
#define NO_BATTERY_MV   2500

enum FetchResult { FETCH_FAILED, FETCH_UNCHANGED, FETCH_NEW_FRAME };

EPaper epaper;

RTC_DATA_ATTR uint32_t bootCount = 0;
RTC_DATA_ATTR uint32_t failCount = 0;
RTC_DATA_ATTR uint8_t apBssid[6];
RTC_DATA_ATTR int32_t apChannel = 0;
RTC_DATA_ATTR uint32_t lastAwakeMs = 0;
RTC_DATA_ATTR uint32_t lastWifiMs = 0;

static String offeredFirmware;

// TLS to the Cloudflare edge, verified against the bundled root CAs (certs.h).
static void setupTls(WiFiClientSecure &client)
{
  client.setCACert(ROOT_CAS);
  client.setHandshakeTimeout(TLS_HANDSHAKE_S);
}

bool verifyRollbackLater()
{
  return true;
}

static const char *wakeReason(const char **action)
{
  switch (esp_sleep_get_wakeup_cause())
  {
  case ESP_SLEEP_WAKEUP_TIMER:
    *action = "poll";
    return "timer";
  case ESP_SLEEP_WAKEUP_EXT1:
  {
    uint64_t pins = esp_sleep_get_ext1_wakeup_status();
    if (pins & (1ULL << PIN_BTN_PREV)) { *action = "prev"; return "button_prev"; }
    if (pins & (1ULL << PIN_BTN_NEXT)) { *action = "next"; return "button_next"; }
    *action = "current";
    return "button_refresh";
  }
  default:
    *action = "current";
    return "power_on";
  }
}

static uint32_t readBatteryMv()
{
  pinMode(PIN_ADC_EN, OUTPUT);
  digitalWrite(PIN_ADC_EN, HIGH);
  delay(10);
  analogReadResolution(12);
  uint32_t sum = 0;
  for (int i = 0; i < 8; i++)
    sum += analogReadMilliVolts(PIN_BAT_ADC);
  digitalWrite(PIN_ADC_EN, LOW);
  return (sum / 8) * 2;
}

static bool waitForWifi(uint32_t timeoutMs)
{
  uint32_t start = millis();
  while (WiFi.status() != WL_CONNECTED)
  {
    if (millis() - start > timeoutMs)
      return false;
    delay(20);
  }
  return true;
}

// Reconnects to the last access point by BSSID and channel to skip the scan, which is most of
// the time the radio is on. Falls back to a normal scan when the AP has moved.
static bool connectWifi()
{
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
#ifdef STATIC_IP
  WiFi.config(IPAddress(STATIC_IP), IPAddress(STATIC_GATEWAY), IPAddress(STATIC_SUBNET), IPAddress(STATIC_DNS));
#endif
  uint32_t start = millis();
  bool ok = false;
  if (apChannel > 0)
  {
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD, apChannel, apBssid);
    ok = waitForWifi(5000);
    if (!ok)
    {
      WiFi.disconnect();
      apChannel = 0;
    }
  }
  if (!ok)
  {
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    ok = waitForWifi(WIFI_TIMEOUT_MS);
  }
  lastWifiMs = millis() - start;
  if (ok)
  {
    memcpy(apBssid, WiFi.BSSID(), 6);
    apChannel = WiFi.channel();
    Serial.printf("Wi-Fi up in %lu ms (channel %ld)\n", (unsigned long)(millis() - start), (long)apChannel);
  }
  return ok;
}

static FetchResult fetchFrame(const char *action, const char *wake, uint32_t batteryMv, float tempC, uint32_t *sleepS)
{
  char url[256];
  snprintf(url, sizeof(url),
           "%s/api/frame?action=%s&wake=%s&battery_mv=%lu&rssi=%d&fw=%s&boot=%lu&temp_c=%.1f&awake_ms=%lu&wifi_ms=%lu",
           SERVER_URL, action, wake, (unsigned long)batteryMv, WiFi.RSSI(), FW_VERSION,
           (unsigned long)bootCount, tempC, (unsigned long)lastAwakeMs, (unsigned long)lastWifiMs);
  Serial.printf("GET %s\n", url);

  WiFiClientSecure client;
  setupTls(client);
  HTTPClient http;
  const char *headers[] = {"X-Sleep-Seconds", "X-Photo", "X-Firmware"};
  http.collectHeaders(headers, 3);
  http.setTimeout(HTTP_TIMEOUT_MS);
  if (!http.begin(client, url))
    return FETCH_FAILED;
  http.addHeader("X-Frame-Key", FRAME_KEY);

  int code = http.GET();
  if (http.hasHeader("X-Sleep-Seconds"))
    *sleepS = http.header("X-Sleep-Seconds").toInt();
  offeredFirmware = http.header("X-Firmware");
  if (code == HTTP_CODE_NO_CONTENT)
  {
    http.end();
    return FETCH_UNCHANGED;
  }
  if (code != HTTP_CODE_OK || http.getSize() != (int)FRAME_BYTES)
  {
    Serial.printf("HTTP %d, size %d\n", code, http.getSize());
    http.end();
    return FETCH_FAILED;
  }

  uint8_t *buf = (uint8_t *)epaper.getPointer();
  NetworkClient *stream = http.getStreamPtr();
  size_t got = 0;
  uint32_t lastData = millis();
  while (got < FRAME_BYTES && millis() - lastData < 10000)
  {
    size_t avail = stream->available();
    if (avail)
    {
      got += stream->readBytes(buf + got, min(avail, (size_t)(FRAME_BYTES - got)));
      lastData = millis();
    }
    else
    {
      delay(2);
    }
  }
  http.end();
  Serial.printf("Received %u bytes, photo %s\n", (unsigned)got, http.header("X-Photo").c_str());
  return got == FRAME_BYTES ? FETCH_NEW_FRAME : FETCH_FAILED;
}

static void updateFirmware()
{
  char url[128];
  snprintf(url, sizeof(url), "%s/firmware.bin", SERVER_URL);
  Serial.printf("OTA %s -> %s from %s\n", FW_VERSION, offeredFirmware.c_str(), url);
  WiFiClientSecure client;
  setupTls(client);
  httpUpdate.rebootOnUpdate(false);
  if (httpUpdate.update(client, url, FW_VERSION, [](HTTPClient *http) { http->addHeader("X-Frame-Key", FRAME_KEY); }) ==
      HTTP_UPDATE_OK)
  {
    Serial.println("OTA done, rebooting");
    Serial.flush();
    esp_restart();
  }
  Serial.printf("OTA failed: %s\n", httpUpdate.getLastErrorString().c_str());
}

static void holdLow(int pin)
{
  pinMode(pin, OUTPUT);
  digitalWrite(pin, LOW);
  gpio_hold_en((gpio_num_t)pin);
}

static void releaseHolds()
{
  const int pins[] = {PIN_PANEL_PWR, PIN_ADC_EN, TFT_CS, TFT_CS1, TFT_DC, TFT_RST, TFT_SCLK, TFT_MOSI};
  for (int pin : pins)
    gpio_hold_dis((gpio_num_t)pin);
}

static void goToSleep(uint32_t seconds)
{
  seconds = constrain(seconds, 60UL, MAX_SLEEP_S);
  lastAwakeMs = millis();
  Serial.printf("Sleeping %lu s\n", (unsigned long)seconds);
  Serial.flush();
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);
  // Plain GPIO levels are lost in deep sleep; hold the panel power switch and the battery divider off,
  // and the panel's control lines low so they cannot back-power the switched-off panel.
  holdLow(PIN_PANEL_PWR);
  holdLow(PIN_ADC_EN);
  holdLow(TFT_CS);
  holdLow(TFT_CS1);
  holdLow(TFT_DC);
  holdLow(TFT_RST);
  holdLow(TFT_SCLK);
  holdLow(TFT_MOSI);
  gpio_deep_sleep_hold_en();

  esp_sleep_enable_timer_wakeup((uint64_t)seconds * 1000000ULL);
  esp_sleep_enable_ext1_wakeup((1ULL << PIN_BTN_REFRESH) | (1ULL << PIN_BTN_PREV) | (1ULL << PIN_BTN_NEXT),
                               ESP_EXT1_WAKEUP_ANY_LOW);
  esp_deep_sleep_start();
}

void setup()
{
  Serial.begin(115200);
  delay(300);
  bootCount++;
  releaseHolds();

  const char *action;
  const char *wake = wakeReason(&action);
  uint32_t batteryMv = readBatteryMv();
  // Chip temperature right after deep sleep, before the radio warms it: close to room temperature.
  float tempC = temperatureRead();
  Serial.printf("\nphoto_frame %s boot %lu wake=%s action=%s battery=%lumV temp=%.1fC\n", FW_VERSION,
                (unsigned long)bootCount, wake, action, (unsigned long)batteryMv, tempC);

  // A LiPo below 3.3 V is nearly empty; Wi-Fi and a refresh would brown it out. Sleep until it is charged.
  if (batteryMv > NO_BATTERY_MV && batteryMv < CRITICAL_MV)
  {
    Serial.println("Battery critical, not waking the radio");
    goToSleep(MAX_SLEEP_S);
  }

  if (!epaper.getPointer())
  {
    Serial.println("No frame buffer: build with PSRAM=opi");
    goToSleep(RETRY_SLEEP_S);
  }

  uint32_t sleepS = DEFAULT_SLEEP_S;
  FetchResult result = connectWifi() ? fetchFrame(action, wake, batteryMv, tempC, &sleepS) : FETCH_FAILED;
  if (result != FETCH_FAILED)
    esp_ota_mark_app_valid_cancel_rollback();
  if (result != FETCH_FAILED && offeredFirmware.length() && offeredFirmware != FW_VERSION)
    updateFirmware();
  WiFi.disconnect(true);
  WiFi.mode(WIFI_OFF);

  if (result == FETCH_NEW_FRAME)
  {
    // The refresh is ~30 s of waiting on the panel's busy line; the CPU does not need 240 MHz for it.
    setCpuFrequencyMhz(80);
    epaper.begin();
    epaper.update();
  }
  if (result != FETCH_FAILED)
  {
    failCount = 0;
    goToSleep(sleepS);
  }

  failCount++;
  Serial.printf("Fetch failed (%lu in a row)\n", (unsigned long)failCount);
  goToSleep(failCount < 3 ? 5UL * 60UL : RETRY_SLEEP_S);
}

void loop()
{
}
