// balkoban - keyboard + joystick input
#include "balkoban.h"

#define INPUT_DELAY   12   // frames before auto-repeat starts
#define INPUT_REPEAT  2    // frames between repeats (+4 frames of slide)

u8 g_held;
u8 g_pressed;
u8 g_released;

static u8 s_repeat_timer;

// RAM is not zeroed at boot (MSXgl ROM crt0), so every state needs explicit init
void ctrl_init(void) {
    g_held = 0;
    g_pressed = 0;
    g_released = 0;
    s_repeat_timer = 0;
}

void ctrl_update(void) {
    u8 joy = Joystick_Read(JOY_PORT_1);
    u8 jd  = JOY_GET_DIR(joy);
    u8 b = 0;

    if ((jd & JOY_INPUT_DIR_UP)    || Keyboard_IsKeyPressed(KEY_UP))    b |= BTN_UP;
    if ((jd & JOY_INPUT_DIR_DOWN)  || Keyboard_IsKeyPressed(KEY_DOWN))  b |= BTN_DOWN;
    if ((jd & JOY_INPUT_DIR_LEFT)  || Keyboard_IsKeyPressed(KEY_LEFT))  b |= BTN_LEFT;
    if ((jd & JOY_INPUT_DIR_RIGHT) || Keyboard_IsKeyPressed(KEY_RIGHT)) b |= BTN_RIGHT;
    if (JOY_GET_A(joy) || Keyboard_IsKeyPressed(KEY_SPACE) ||
        Keyboard_IsKeyPressed(KEY_RETURN))                              b |= BTN_OK;
    if (JOY_GET_B(joy) || Keyboard_IsKeyPressed(KEY_ESC) ||
        Keyboard_IsKeyPressed(KEY_M))                                   b |= BTN_B;
    if (Keyboard_IsKeyPressed(KEY_BS))                                  b |= BTN_BS;
    if (Keyboard_IsKeyPressed(KEY_F1))                                  b |= BTN_RESET;

    g_pressed  = b & (u8)~g_held;
    g_released = g_held & (u8)~b;
    g_held = b;
}

// Direction for the play field: immediate on press, then auto-repeat
u8 ctrl_dir_repeat(void) {
    u8 dir = g_held & BTN_DIRS;
    if (!dir) {
        s_repeat_timer = 0;
        return 0;
    }
    if (g_pressed & BTN_DIRS) {
        s_repeat_timer = INPUT_DELAY;
        return g_pressed & BTN_DIRS;   // newest direction wins
    }
    if (s_repeat_timer) {
        s_repeat_timer--;
        return 0;
    }
    s_repeat_timer = INPUT_REPEAT;
    return dir;
}

void ctrl_wait_release(void) {
    do {
        Halt();
        ctrl_update();
    } while (g_held);
}
