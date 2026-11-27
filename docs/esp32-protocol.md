# ESP32 ↔ Server protocol

What travels over the line between an ESP32 controller and the server. Both sides follow this
document: the server (`apps/api/app/access/device_endpoint.py`) and the firmware.

## Overview

```
ESP32                                   Server
  │── connect /api/devices/ws ─────────►│
  │── init ────────────────────────────►│
  │◄─────────────────────── success_init│
  │── pulse (every 15 s) ──────────────►│
  │            ...                      │
  │◄───────────────────────────── unlock│
  │── feedback ────────────────────────►│
```

## General rules

- All messages are **JSON objects**.
- Every message has a `type` field that says what kind of message it is.
- Extra fields are **ignored**.
- Missing required fields → error message + connection closed.

---

## 0. Errors

Invalid JSON → the server sends this and **closes the connection**:

```json
{
  "type": "error",
  "msg": "Invalid request format"
}
```

Valid JSON, but an unknown `type` or a malformed message → the same, with
`"msg": "Invalid JSON request"`.

## 1. Connecting and init

**ESP32 → Server.** Connect to `wss://<server>/api/devices/ws`, then send at once (within 40 s):

```json
{
  "type": "init",
  "id": "<device_id>",
  "key": "<the device's secret key>"
}
```

`id` and `key` are printed once by the server when the device is registered:

```bash
uv run python -m app.access.devices add <entrance id> "Главен вход"
```

They go into `secrets.h` on the ESP32. The key travels only inside `wss://` (TLS). The server stores
only its SHA-256, so a lost key cannot be shown again: issue a new one with
`uv run python -m app.access.devices key <device id>` (the old one stops working at once).

**Server → ESP32.** On success:

```json
{
  "type": "success_init"
}
```

On failure (wrong key, unknown device, missing field...), then the connection is closed:

```json
{
  "type": "error",
  "msg": "Init failed"
}
```

The answer is the same for every reason, so a stranger learns nothing. The server log says which
reason it was.

## 2. Pulse

**ESP32 → Server**, every **15 seconds**:

```json
{
  "type": "pulse"
}
```

If the server hears nothing for **40 seconds**, it closes the connection and shows the device as
offline.

## 3. Unlock

**Server → ESP32:**

```json
{
  "type": "unlock",
  "request_id": "7d6c1f0e-3b4a-4c8e-9a51-2f0d8e6b1c3a",
  "expires_at": 1795969810
}
```

- `request_id`: the ESP32 runs each command **at most once**. If it has already seen this id, it
  ignores the command.
- `expires_at`: **Unix time in seconds (UTC)**, about 10 seconds after the press. The ESP32 must
  **refuse** the command if this moment has passed (its clock comes from NTP).

**ESP32 → Server**, after trying to unlock:

```json
{
  "type": "feedback",
  "request_id": "7d6c1f0e-3b4a-4c8e-9a51-2f0d8e6b1c3a",
  "code": 200
}
```

- `code: 200`: the command was carried out. The app then says "the command was executed".
- Any other number: it was not (expired, already seen, servo error...). The app says the
  controller reported an error.

An answer counts only once, only from the controller the command went to, and only up to 5 seconds
after `expires_at`.

## 4. Lost connection

If the connection drops for any reason, wait **5 seconds**, then connect again and send `init`.
Repeat until it succeeds.

A new connection with the same `id` replaces the old one: the server closes the old line.

---

## ❓ Open questions for the ESP32 side

1. **Certificate:** does the ESP32 check the server's TLS certificate? Without that check
   (`setInsecure()`), a fake server on the building's network could receive the key in `init`.
2. **Failure codes:** what can go wrong when unlocking, and which `code` should each case send?
   The server treats every code other than `200` as a failure, so this is only for the log.
3. **What does `code: 200` mean** on the device: "the servo was commanded", or "the door was
   confirmed open" by a sensor (feedback servo, limit switch, reed switch)?
4. **Where is the ESP32 mounted?** It should sit on the inside of the door: whoever reaches it can
   open the door without any key.
