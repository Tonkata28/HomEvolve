/* Native WSS client. No HTTP polling, no Socket.IO, no incoming device port.
   Servo PWM and movement use the original calibrated sketch; PWM stays attached.
   The WSS object belongs exclusively to networkTask; the main loop owns the servo.
*/
#include <Arduino.h>
#include <ArduinoJson.h>
#include <WebSocketsClient.h>
#include <WiFi.h>
#include <Preferences.h>
#include <atomic>
#include <math.h>
#include <time.h>
#include <sys/time.h>
#include <esp_arduino_version.h>
#include <esp_system.h>
#if ESP_ARDUINO_VERSION_MAJOR >= 4
#include <psa/crypto.h>
#else
#include <mbedtls/md.h>
#endif
#include "include/secrets.h"

const int SERVO_PIN = 18;
const unsigned long MOVE_TIME_MS = 3000;
const unsigned long OPEN_HOLD_MS = 10000;
const unsigned long PULSE_INTERVAL_MS = 1000;
bool servoReady = false;

void setPulse(unsigned int pulseUs) {
  unsigned int duty = (pulseUs * 65536UL) / 20000UL;
  ledcWrite(SERVO_PIN, duty);
}

void moveSmoothly(int fromUs, int toUs) {
  unsigned long start = millis();

  while (true) {
    unsigned long elapsed = millis() - start;

    if (elapsed >= MOVE_TIME_MS) {
      break;
    }

    float progress = (float)elapsed / MOVE_TIME_MS;

    // Плавно начало и край.
    float smooth = 0.5f - 0.5f * cosf(progress * PI);

    unsigned int pulseUs =
        lroundf(fromUs + (toUs - fromUs) * smooth);

    setPulse(pulseUs);
    delay(20);
  }

  setPulse(toUs);
}

struct Command {
  char request[37];
  char connection[37];
  uint32_t validUntil;
  uint32_t epoch;
};
struct Result { Command command; int code; };
// Explicit declaration keeps Arduino-generated prototypes after the custom types.
void sendResult(const Command& command, int code);
QueueHandle_t commands;
QueueHandle_t results;
std::atomic<bool> busy{false};
std::atomic<uint32_t> connectionEpoch{0};
WebSocketsClient line;
String connectionId;
bool authenticated = false;
bool controllerReady = false;
uint32_t lastPulse = 0;
Preferences replay;
unsigned int replayHead = 0;
String previousIds[16];
#if ESP_ARDUINO_VERSION_MAJOR >= 4
mbedtls_svc_key_id_t signingKey = 0;
#endif

bool validUuid(const String& text) {
  if (text.length() != 36) return false;
  for (int i = 0; i < 36; ++i) {
    if (i == 8 || i == 13 || i == 18 || i == 23) { if (text[i] != '-') return false; }
    else if (!((text[i] >= '0' && text[i] <= '9') || (text[i] >= 'a' && text[i] <= 'f'))) return false;
  }
  return true;
}
String signature(const String& message) {
  uint8_t digest[32]; char hex[65];
#if ESP_ARDUINO_VERSION_MAJOR >= 4
  size_t written = 0;
  if (psa_mac_compute(signingKey, PSA_ALG_HMAC(PSA_ALG_SHA_256),
      (const uint8_t*)message.c_str(), message.length(), digest, sizeof(digest), &written)
      != PSA_SUCCESS || written != 32) return "";
#else
  auto info = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (mbedtls_md_hmac(info, (const uint8_t*)DEVICE_KEY, strlen(DEVICE_KEY),
      (const uint8_t*)message.c_str(), message.length(), digest) != 0) return "";
#endif
  for (int i = 0; i < 32; ++i) snprintf(hex + 2 * i, 3, "%02x", digest[i]);
  return String(hex);
}
bool clockReady() { return time(nullptr) >= 1704067200; }
uint64_t nowMs() {
  timeval tv; gettimeofday(&tv, nullptr);
  return (uint64_t)tv.tv_sec * 1000 + tv.tv_usec / 1000;
}
void sendResult(const Command& command, int code) {
  JsonDocument body;
  body["type"] = "feedback";
  body["request_id"] = command.request; body["code"] = code;
  String text; serializeJson(body, text); line.sendTXT(text);
}
void event(WStype_t type, uint8_t* payload, size_t length) {
  if (type == WStype_DISCONNECTED) {
    authenticated = false; connectionId = ""; connectionEpoch.fetch_add(1);
    Serial.println("WSS disconnected; a running servo cycle still returns to its start.");
    return;
  }
  if (type == WStype_CONNECTED) {
    JsonDocument auth;
    auth["type"] = "init"; auth["id"] = DEVICE_ID; auth["key"] = DEVICE_KEY;
    String text; serializeJson(auth, text); line.sendTXT(text);
    return;
  }
  if (type != WStype_TEXT || length > 2048) return;
  JsonDocument body;
  if (deserializeJson(body, payload, length)) { line.disconnect(); return; }
  String kind = body["type"] | "";
  if (kind == "error") {
    Serial.println("Server rejected the WebSocket message; check configuration/protocol.");
    line.disconnect(); return;
  }
  if (kind == "success_init") {
    String id = body["connection_id"] | "";
    if (!validUuid(id)) { line.disconnect(); return; }
    connectionId = id; authenticated = true; connectionEpoch.fetch_add(1); lastPulse = millis();
    Serial.println("WSS authenticated. Waiting for an unlock command.");
    return;
  }
  if (!authenticated) return;
  if (kind != "unlock" || !clockReady()) return;
  String device = DEVICE_ID;
  String connection = body["connection_id"] | "";
  String request = body["request_id"] | "";
  String received = body["signature"] | "";
  if (device != DEVICE_ID || connection != connectionId || !validUuid(request)
      || !body["expires_at"].is<uint64_t>()) return;
  uint64_t expiry = body["expires_at"].as<uint64_t>();
  String message = "v2|" + device + "|" + connection + "|" + request + "|unlock|" + String(expiry);
  String expected = signature(message);
  if (received.length() != 64 || expected.length() != 64) return;
  uint8_t different = 0;
  for (int i = 0; i < 64; ++i) different |= received[i] ^ expected[i];
  if (different) return;
  if (expiry > UINT64_MAX / 1000) return;
  uint64_t expiryMs = expiry * 1000;
  uint64_t now = nowMs();
  for (const String& old : previousIds) if (request == old) return;
  Command command{};
  request.toCharArray(command.request, sizeof(command.request));
  connection.toCharArray(command.connection, sizeof(command.connection));
  if (expiryMs <= now) { sendResult(command, 408); return; }
  if (expiryMs - now > 11000) return;
  command.validUntil = millis() + (uint32_t)(expiryMs - now);
  command.epoch = connectionEpoch.load();
  if (busy.exchange(true)) { sendResult(command, 409); return; }
  // Persist BEFORE movement: power loss must never replay an accepted command.
  String slot = "id" + String(replayHead);
  if (replay.putString(slot.c_str(), request) == 0) {
    busy.store(false); sendResult(command, 500); return;
  }
  previousIds[replayHead] = request;
  replayHead = (replayHead + 1) % 16;
  replay.putUInt("head", replayHead);
  if (xQueueSend(commands, &command, 0) != pdTRUE) {
    busy.store(false); sendResult(command, 500);
  }
}
void networkTask(void*) {
  if (controllerReady) {
    if (!replay.begin("homevolve-wss", false)) {
      Serial.println("Replay storage failed. WSS disabled; Wi-Fi can still connect.");
      controllerReady = false;
    } else {
      replayHead = replay.getUInt("head", 0) % 16;
      for (int i = 0; i < 16; ++i) previousIds[i] = replay.getString(("id" + String(i)).c_str());
    }
  }
  WiFi.onEvent([](WiFiEvent_t, WiFiEventInfo_t info) {
    // No SSID, password or device key is printed.
    Serial.printf("[WiFi] disconnected; reason=%u\n", info.wifi_sta_disconnected.reason);
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.mode(WIFI_STA); WiFi.setAutoReconnect(true); WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  configTime(0, 0, "pool.ntp.org", "time.cloudflare.com");
  if (controllerReady) {
    line.onEvent(event);
    line.setReconnectInterval(5000);
    line.enableHeartbeat(15000, 10000, 2);
    // Verified TLS only: never setInsecure(), never an unverified beginSSL().
    line.beginSslWithCA(WS_HOST, WS_PORT, "/api/devices/ws", ROOT_CA, "");
  }
  uint32_t lastStatus = 0;
  bool hadWifi = false;
  Serial.println("Connecting to Wi-Fi, then synchronizing time with NTP...");
  for (;;) {
    bool wifi = WiFi.status() == WL_CONNECTED;
    if (!wifi && hadWifi) {
      Serial.println("Wi-Fi disconnected. Reconnecting...");
      if (controllerReady) line.disconnect();
    }
    if (wifi && !hadWifi) {
      Serial.print("Wi-Fi connected. ESP32 IP: "); Serial.println(WiFi.localIP());
      if (!controllerReady)
        Serial.println("Wi-Fi is ready. Configure server, device key and CA before WSS can start.");
    }
    hadWifi = wifi;
    if ((!wifi || !clockReady()) && millis() - lastStatus >= 10000) {
      lastStatus = millis();
      Serial.println(wifi ? "Waiting for NTP time..." : "Waiting for 2.4 GHz Wi-Fi...");
      // The Wi-Fi driver already handles reconnection. Calling reconnect here while
      // association is in progress caused "sta is connecting" errors every ten seconds.
      if (!wifi) Serial.printf("[WiFi] status=%d; automatic connection in progress\n", WiFi.status());
    }
    if (controllerReady && wifi && clockReady()) {
      line.loop();
      if (authenticated && millis() - lastPulse >= PULSE_INTERVAL_MS) {
        String pulse = "{\"type\":\"pulse\"}";
        line.sendTXT(pulse); lastPulse = millis();
      }
    }
    Result result{};
    if (xQueueReceive(results, &result, 0) == pdTRUE) {
      // A result from an old connection is never resent on a new connection.
      if (authenticated && connectionId == result.command.connection) sendResult(result.command, result.code);
      busy.store(false);
    }
    vTaskDelay(pdMS_TO_TICKS(5));
  }
}
void setup() {
  Serial.begin(115200);
  servoReady = ledcAttach(SERVO_PIN, 50, 16);

  if (!servoReady) {
    Serial.println("Greshka pri nastroykata.");
    return;
  }

  setPulse(1000);
  delay(1000);
  Serial.printf("[BOOT] HomEvolve WSS; reset_reason=%d\n", (int)esp_reset_reason());
  if (!strlen(WIFI_SSID)) {
    Serial.println("Fill WIFI_SSID and WIFI_PASSWORD in include/secrets.h, then upload again."); return;
  }
  controllerReady = validUuid(DEVICE_ID) && String(DEVICE_ID) != "00000000-0000-0000-0000-000000000000"
      && strlen(DEVICE_KEY) == 64 && strlen(WS_HOST)
      && String(WS_HOST) != "your-api-host.example" && strstr(ROOT_CA, "BEGIN CERTIFICATE")
      && !strstr(ROOT_CA, "REPLACE_WITH_THE_REAL_ROOT_CA");
#if ESP_ARDUINO_VERSION_MAJOR >= 4
  if (controllerReady) {
  psa_key_attributes_t attributes = PSA_KEY_ATTRIBUTES_INIT;
  psa_set_key_usage_flags(&attributes, PSA_KEY_USAGE_SIGN_MESSAGE);
  psa_set_key_algorithm(&attributes, PSA_ALG_HMAC(PSA_ALG_SHA_256));
  psa_set_key_type(&attributes, PSA_KEY_TYPE_HMAC);
  psa_set_key_bits(&attributes, strlen(DEVICE_KEY) * 8);
  if (psa_crypto_init() != PSA_SUCCESS || psa_import_key(&attributes,
      (const uint8_t*)DEVICE_KEY, strlen(DEVICE_KEY), &signingKey) != PSA_SUCCESS) {
    Serial.println("HMAC setup failed. WSS disabled; Wi-Fi can still connect.");
    controllerReady = false;
  }
  psa_reset_key_attributes(&attributes);
  }
#endif
  commands = xQueueCreate(1, sizeof(Command)); results = xQueueCreate(1, sizeof(Result));
  if (!commands || !results) { Serial.println("Queue setup failed."); return; }
  if (xTaskCreatePinnedToCore(networkTask, "homevolve-wss", 12288, nullptr, 1, nullptr, 0) != pdPASS)
    Serial.println("WSS task could not start.");
}
void loop() {
  if (!servoReady) {
    delay(1000);
    return;
  }

  // Networking only decides when the original movement pair starts.
  if (!commands) { delay(1000); return; }
  Command command{};
  if (xQueueReceive(commands, &command, pdMS_TO_TICKS(20)) != pdTRUE) return;
  bool valid = (int32_t)(command.validUntil - millis()) > 0
      && command.epoch == connectionEpoch.load() && WiFi.status() == WL_CONNECTED;
  if (valid) {
    Serial.println("0 -> 90");
    moveSmoothly(1000, 1800);

    Serial.println("Open: holding for 10 seconds");
    delay(OPEN_HOLD_MS);

    Serial.println("90 -> 0");
    moveSmoothly(1800, 1000);
  }
  Result result{command, valid ? 200 : 408};
  xQueueSend(results, &result, portMAX_DELAY);
}
