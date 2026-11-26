// balkoban MSXgl configuration
#pragma once

//-- Use MSX2 config as base
#include "msxgl_config_msx2.h"

//-- Options added in newer MSXgl versions (explicit defaults to silence warnings)
#define INPUT_KB_AS_JOYSTICK   FALSE
#define PRINT_USE_MULTIFONT    FALSE
#define PSG_USE_CHANNEL        TRUE
#define PSG_DEVICE             PSG_DEVICE_INTERN
