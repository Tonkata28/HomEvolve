// PlatformIO builds the same sketch Arduino IDE displays.
// Arduino IDE also visits src/, so compile this wrapper only for PlatformIO.
#ifdef HOMEVOLVE_PLATFORMIO
#include "../esp32.ino"
#endif
