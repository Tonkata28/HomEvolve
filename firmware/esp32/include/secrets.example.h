#pragma once
// Copy to secrets.h (ignored by git). Fill locally, never paste keys/passwords into chat.
const char* WIFI_SSID = "";
const char* WIFI_PASSWORD = "";
const char* WS_HOST = "your-api-host.example";  // API host, without https:// or a path
const unsigned short WS_PORT = 443;
const char* DEVICE_ID = "00000000-0000-0000-0000-000000000000";
const char* DEVICE_KEY = ""; // 64 hex chars from python -m app.access.devices add/rotate
// The trusted root CA for the API certificate. Connections fail closed when missing or invalid.
const char* ROOT_CA = R"PEM(
-----BEGIN CERTIFICATE-----
REPLACE_WITH_THE_REAL_ROOT_CA
-----END CERTIFICATE-----
)PEM";
