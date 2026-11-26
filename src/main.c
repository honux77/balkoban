// balkoban - MSX2 Sokoban by Honux
// MSXgl / SCREEN 4 (GRAPHIC3) / ROM_32K
// 16x16 metatiles (4 hardware patterns each), 16x16 layered player sprite

#include "msxgl.h"
#include "psg.h"
#include "levels.h"
#include "gfx.h"

//=============================================================================
// CONSTANTS
//=============================================================================

// Map cell values (must match tools/map2c.py and TILES order in gfx2msx.py)
#define TILE_EMPTY    0
#define TILE_WALL     1
#define TILE_BOX      2
#define TILE_GOAL     3
#define TILE_BOX_GOAL 4
#define TILE_FLOOR    5
#define TILE_WALL_TOP 6

// Hardware pattern layout: game tile t uses patterns t*4 .. t*4+3 (TL,TR,BL,BR)
#define PAT_DIGIT0    32   // '0'..'9' at 32..41
#define PAT_L         48
#define PAT_V         49
#define PAT_M         50
#define PAT_BLANK     0    // TILE_EMPTY quadrant = solid black

#define SCR_W         32
#define SCR_H         24
#define STATUS_ROW    (SCR_H - 1)

#define MAX_W         16
#define MAX_H         11

// SCREEN 4 (GRAPHIC3) VRAM addresses
#define VRAM_PT0      0x0000u   // pattern table bank0 (rows 0-7)
#define VRAM_PT1      0x0800u   // bank1 (rows 8-15)
#define VRAM_PT2      0x1000u   // bank2 (rows 16-23)
#define VRAM_NT       0x1800u   // name table (32x24)
#define VRAM_CT0      0x2000u   // color table bank0
#define VRAM_CT1      0x2800u   // color table bank1
#define VRAM_CT2      0x3000u   // color table bank2
#define VRAM_SAT      0x1E00u   // sprite attribute table
#define VRAM_SCT      0x1C00u   // sprite color table (SAT - 0x200)
#define VRAM_SPT      0x3800u   // sprite pattern table

// Input repeat timing (frames @ 60Hz)
#define INPUT_DELAY   18
#define INPUT_REPEAT  6

#define UNDO_MAX      250

#define WIN_FLASH     45   // ~0.75 sec
#define IDLE_FRAMES   10   // walk pose -> standing pose

//=============================================================================
// DATA TYPES
//=============================================================================

typedef struct {
    u8 px, py;    // player position before move
    i8 bx, by;    // box position before push (-1 = no push)
    i8 bc_delta;  // change to g_boxes this move
} UndoEntry;

//=============================================================================
// GRAPHICS DATA (ROM) - font only; tiles/sprites/palette come from gfx.h
//=============================================================================

const u8 g_digit_pat[10][8] = {
    { 0x3C, 0x66, 0x6E, 0x76, 0x66, 0x66, 0x3C, 0x00 },  // 0
    { 0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00 },  // 1
    { 0x3C, 0x66, 0x06, 0x0C, 0x18, 0x30, 0x7E, 0x00 },  // 2
    { 0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00 },  // 3
    { 0x06, 0x0E, 0x1E, 0x36, 0x7F, 0x06, 0x06, 0x00 },  // 4
    { 0x7E, 0x60, 0x7C, 0x06, 0x06, 0x66, 0x3C, 0x00 },  // 5
    { 0x1C, 0x30, 0x60, 0x7C, 0x66, 0x66, 0x3C, 0x00 },  // 6
    { 0x7E, 0x06, 0x0C, 0x18, 0x30, 0x30, 0x30, 0x00 },  // 7
    { 0x3C, 0x66, 0x66, 0x3C, 0x66, 0x66, 0x3C, 0x00 },  // 8
    { 0x3C, 0x66, 0x66, 0x3E, 0x06, 0x0C, 0x38, 0x00 },  // 9
};

const u8 g_letter_pat[3][8] = {
    { 0x60, 0x60, 0x60, 0x60, 0x60, 0x60, 0x7E, 0x00 },  // L
    { 0x66, 0x66, 0x66, 0x66, 0x3C, 0x18, 0x18, 0x00 },  // V
    { 0xC3, 0xE7, 0xFF, 0xDB, 0xC3, 0xC3, 0xC3, 0x00 },  // M
};

//=============================================================================
// GAME STATE (RAM)
//=============================================================================

u8  g_map[MAX_H][MAX_W];
u8  g_map_w, g_map_h;
u8  g_off_x, g_off_y;   // top-left of map in 8x8 character cells
u8  g_px, g_py;
u8  g_boxes;
u8  g_level;
u16 g_moves;
UndoEntry g_undo[UNDO_MAX];
u8  g_undo_count;

u8  g_sound_timer;
u8  g_input_timer;
u8  g_last_dir;      // JOY_INPUT_DIR_xxx bit mask of last direction
u8  g_player_dir;    // 0=right 1=left 2=up 3=down
u8  g_player_frame;  // 0..2 (1 = standing)
u8  g_step;          // alternates walk frame 0/2
u8  g_idle_timer;
u8  g_spr_shown;     // (dir*FRAMES+frame) currently in SCT, 0xFF = none

//=============================================================================
// VDP HELPERS
//=============================================================================

#define VPOKE(addr, val)  VDP_Poke_16K((val), (u16)(addr))
#define NT_POKE(sx, sy, t) VPOKE(VRAM_NT + (u16)(sy) * 32 + (sx), (t))

//=============================================================================
// GFX INIT
//=============================================================================

void load_all_patterns(void) {
    u8 t, bank, i;
    u8 col[8];
    u16 pt, ct;

    for (bank = 0; bank < 3; bank++) {
        pt = (u16)bank << 11;              // 0x0000 / 0x0800 / 0x1000
        ct = VRAM_CT0 + ((u16)bank << 11); // 0x2000 / 0x2800 / 0x3000

        // Game tiles: GFX_TILE_COUNT * 4 patterns
        VDP_WriteVRAM_16K(g_tile_pat, pt, GFX_TILE_COUNT * 32);
        VDP_WriteVRAM_16K(g_tile_col, ct, GFX_TILE_COUNT * 32);

        // Digits (white) and letters (yellow) on black
        for (i = 0; i < 8; i++) col[i] = (u8)((COL_WHITE << 4) | COL_BLACK);
        for (t = 0; t < 10; t++) {
            VDP_WriteVRAM_16K(g_digit_pat[t], pt + (u16)(PAT_DIGIT0 + t) * 8, 8);
            VDP_WriteVRAM_16K(col,            ct + (u16)(PAT_DIGIT0 + t) * 8, 8);
        }
        for (i = 0; i < 8; i++) col[i] = (u8)((COL_YELLOW << 4) | COL_BLACK);
        for (t = 0; t < 3; t++) {
            VDP_WriteVRAM_16K(g_letter_pat[t], pt + (u16)(PAT_L + t) * 8, 8);
            VDP_WriteVRAM_16K(col,             ct + (u16)(PAT_L + t) * 8, 8);
        }
    }
}

void load_sprites(void) {
    u8 i;
    VDP_WriteVRAM_16K(g_spr_pat, VRAM_SPT, sizeof(g_spr_pat));
    for (i = 0; i < 32; i++)
        VPOKE(VRAM_SAT + (u16)i * 4, 0xD8);   // 216 = end of sprite list
    g_spr_shown = 0xFF;
}

void init_screen(void) {
    VDP_SetMode(VDP_MODE_GRAPHIC3);
    VDP_SetPalette(g_palette);
    VDP_SetColor(COL_BLACK);
    VDP_SetSpriteFlag(VDP_SPRITE_SIZE_16);
    VDP_FillVRAM_16K(PAT_BLANK, VRAM_NT, (u16)SCR_W * SCR_H);
    load_all_patterns();
    load_sprites();
}

//=============================================================================
// SOUND
//=============================================================================

void sound_init(void) {
    PSG_SetMixer(0x3E); // channel A tone on, rest off
    PSG_SetVolume(0, 0);
}

void sound_play(u16 period, u8 vol, u8 dur) {
    PSG_SetTone(0, period);
    PSG_SetVolume(0, vol);
    g_sound_timer = dur;
}

void sound_update(void) {
    if (g_sound_timer) {
        g_sound_timer--;
        if (!g_sound_timer) PSG_SetVolume(0, 0);
    }
}

//=============================================================================
// LEVEL LOADING
//=============================================================================

void load_level(u8 idx) {
    const u8* src = g_level_data + g_level_offsets[idx];
    u8 w    = *src++;
    u8 h    = *src++;
    u8 x, y, val;

    g_map_w      = w;
    g_map_h      = h;
    g_px         = *src++;
    g_py         = *src++;
    g_boxes      = *src++;
    g_off_x      = (u8)(SCR_W - w * 2) >> 1;
    g_off_y      = (u8)(SCR_H - 2 - h * 2) >> 1;   // bottom 2 rows = status
    g_moves      = 0;
    g_undo_count = 0;
    g_level      = idx;
    g_player_dir   = 3;   // face the player
    g_player_frame = 1;

    // Unpack nibbles
    x = 0; y = 0;
    while (y < h) {
        val = *src++;
        g_map[y][x] = val & 0x0F;
        x++;
        if (x < w) {
            g_map[y][x] = (val >> 4) & 0x0F;
            x++;
        }
        if (x >= w) { x = 0; y++; }
    }
}

//=============================================================================
// DISPLAY
//=============================================================================

void draw_tile_at(u8 cx, u8 cy) {
    u8 p = g_map[cy][cx] << 2;
    u16 addr = VRAM_NT + (u16)(g_off_y + cy * 2) * 32 + g_off_x + cx * 2;
    VPOKE(addr,      p);
    VPOKE(addr + 1,  p + 1);
    VPOKE(addr + 32, p + 2);
    VPOKE(addr + 33, p + 3);
}

void draw_level(void) {
    u8 x, y;
    VDP_FillVRAM_16K(PAT_BLANK, VRAM_NT, (u16)SCR_W * SCR_H);
    for (y = 0; y < g_map_h; y++)
        for (x = 0; x < g_map_w; x++)
            draw_tile_at(x, y);
}

// Write a number at screen position (sx, sy), right-aligned, 'digits' wide
void draw_number(u8 sx, u8 sy, u16 val, u8 digits) {
    u8 buf[5];
    u8 i;
    for (i = digits; i--;) {
        buf[i] = PAT_DIGIT0 + (u8)(val % 10);
        val /= 10;
    }
    for (i = 0; i < digits; i++)
        NT_POKE(sx + i, sy, buf[i]);
}

void draw_status(void) {
    NT_POKE(1,  STATUS_ROW, PAT_L);
    NT_POKE(2,  STATUS_ROW, PAT_V);
    draw_number(4, STATUS_ROW, (u16)g_level + 1, 3);
    NT_POKE(10, STATUS_ROW, PAT_M);
    NT_POKE(11, STATUS_ROW, PAT_V);
    draw_number(13, STATUS_ROW, g_moves, 5);
}

void draw_player(void) {
    u8 i;
    u8 anim = g_player_dir * GFX_SPR_FRAMES + g_player_frame;
    u8 sx = (u8)((g_off_x + g_px * 2) << 3);
    u8 sy = (u8)(((g_off_y + g_py * 2) << 3) - 1);
    u16 sat = VRAM_SAT;

    // Per-line colours only need rewriting when the frame changes
    if (anim != g_spr_shown) {
        VDP_WriteVRAM_16K(g_spr_col + (u16)anim * (GFX_SPR_LAYERS * 16),
                          VRAM_SCT, GFX_SPR_LAYERS * 16);
        g_spr_shown = anim;
    }
    for (i = 0; i < GFX_SPR_LAYERS; i++) {
        VPOKE(sat++, sy);
        VPOKE(sat++, sx);
        VPOKE(sat++, (u8)((anim * GFX_SPR_LAYERS + i) << 2));
        VPOKE(sat++, 0);
    }
}

void hide_player(void) {
    VPOKE(VRAM_SAT, 0xD8);
}

//=============================================================================
// GAME LOGIC
//=============================================================================

bool try_move(i8 dx, i8 dy) {
    i8 nx = (i8)g_px + dx;
    i8 ny = (i8)g_py + dy;
    u8 dest, bdest;
    i8 bx2, by2;
    i8 bc_delta;

    if (nx < 0 || nx >= (i8)g_map_w || ny < 0 || ny >= (i8)g_map_h)
        return false;

    dest = g_map[ny][nx];

    if (dest == TILE_FLOOR || dest == TILE_GOAL) {
        // Simple move
        if (g_undo_count < UNDO_MAX) {
            g_undo[g_undo_count].px = g_px;
            g_undo[g_undo_count].py = g_py;
            g_undo[g_undo_count].bx = -1;
            g_undo[g_undo_count].by = -1;
            g_undo[g_undo_count].bc_delta = 0;
            g_undo_count++;
        }
        g_px = (u8)nx; g_py = (u8)ny;
        g_moves++;
        sound_play(80, 6, 3);
        return true;
    }

    if (dest != TILE_BOX && dest != TILE_BOX_GOAL)
        return false;   // wall / outside

    // Box push
    bx2 = nx + dx; by2 = ny + dy;
    if (bx2 < 0 || bx2 >= (i8)g_map_w || by2 < 0 || by2 >= (i8)g_map_h)
        return false;

    bdest = g_map[by2][bx2];
    if (bdest != TILE_FLOOR && bdest != TILE_GOAL) return false;

    bc_delta = 0;
    if (dest == TILE_BOX_GOAL) bc_delta++;  // box leaves goal
    if (bdest == TILE_GOAL)    bc_delta--;  // box enters goal

    if (g_undo_count < UNDO_MAX) {
        g_undo[g_undo_count].px = g_px;
        g_undo[g_undo_count].py = g_py;
        g_undo[g_undo_count].bx = (i8)nx;
        g_undo[g_undo_count].by = (i8)ny;
        g_undo[g_undo_count].bc_delta = bc_delta;
        g_undo_count++;
    }

    g_map[ny][nx]   = (dest == TILE_BOX_GOAL) ? TILE_GOAL  : TILE_FLOOR;
    g_map[by2][bx2] = (bdest == TILE_GOAL)    ? TILE_BOX_GOAL : TILE_BOX;

    draw_tile_at((u8)nx, (u8)ny);
    draw_tile_at((u8)bx2, (u8)by2);

    g_boxes = (u8)((i8)g_boxes + bc_delta);
    g_px = (u8)nx; g_py = (u8)ny;
    g_moves++;

    if (bdest == TILE_GOAL)
        sound_play(40, 15, 10);  // high note on goal
    else
        sound_play(200, 10, 5);  // thud for push
    return true;
}

void undo_move(void) {
    UndoEntry* e;
    if (!g_undo_count) return;
    g_undo_count--;
    e = &g_undo[g_undo_count];

    if (e->bx >= 0) {
        i8 dx  = (i8)g_px - (i8)e->px;
        i8 dy  = (i8)g_py - (i8)e->py;
        u8 bx2 = (u8)((i8)e->bx + dx);
        u8 by2 = (u8)((i8)e->by + dy);
        u8 cur_box    = g_map[by2][bx2];
        u8 orig_under = g_map[e->by][e->bx];

        g_map[e->by][e->bx] = (orig_under == TILE_GOAL) ? TILE_BOX_GOAL : TILE_BOX;
        g_map[by2][bx2]     = (cur_box == TILE_BOX_GOAL) ? TILE_GOAL : TILE_FLOOR;

        draw_tile_at(e->bx, e->by);
        draw_tile_at(bx2, by2);

        g_boxes = (u8)((i8)g_boxes - e->bc_delta);
    }

    g_px = e->px; g_py = e->py;
    if (g_moves) g_moves--;
    sound_play(120, 5, 3);
}

void start_level(u8 idx) {
    load_level(idx);
    draw_level();
    draw_status();
    draw_player();
}

//=============================================================================
// INPUT
//=============================================================================

// Returns JOY_INPUT_DIR_xxx bitfield for current frame (with repeat logic)
u8 get_direction(void) {
    u8 joy  = Joystick_Read(JOY_PORT_1);
    u8 jdir = JOY_GET_DIR(joy);
    u8 dir = 0;
    if ((jdir & JOY_INPUT_DIR_UP)    || Keyboard_IsKeyPressed(KEY_UP))    dir |= JOY_INPUT_DIR_UP;
    if ((jdir & JOY_INPUT_DIR_DOWN)  || Keyboard_IsKeyPressed(KEY_DOWN))  dir |= JOY_INPUT_DIR_DOWN;
    if ((jdir & JOY_INPUT_DIR_LEFT)  || Keyboard_IsKeyPressed(KEY_LEFT))  dir |= JOY_INPUT_DIR_LEFT;
    if ((jdir & JOY_INPUT_DIR_RIGHT) || Keyboard_IsKeyPressed(KEY_RIGHT)) dir |= JOY_INPUT_DIR_RIGHT;

    if (!dir) {
        g_input_timer = 0;
        g_last_dir = 0;
        return 0;
    }
    if (dir != g_last_dir) {
        g_last_dir = dir;
        g_input_timer = INPUT_DELAY;
        return dir;  // new direction: immediate
    }
    if (g_input_timer) {
        g_input_timer--;
        return 0;
    }
    g_input_timer = INPUT_REPEAT;
    return dir;
}

bool get_undo_pressed(void) {
    u8 joy = Joystick_Read(JOY_PORT_1);
    return JOY_GET_B(joy) || Keyboard_IsKeyPressed(KEY_BACK) ||
           Keyboard_IsKeyPressed(KEY_SPACE);
}

bool get_reset_pressed(void) {
    return Keyboard_IsKeyPressed(KEY_ESC) || Keyboard_IsKeyPressed(KEY_F1);
}

//=============================================================================
// WIN SEQUENCE
//=============================================================================

void win_flash(void) {
    u8 i;
    u16 p;
    for (i = 0; i < WIN_FLASH; i++) {
        sound_update();
        Halt();
    }
    for (p = 200; p >= 20; p -= 10) {   // short ascending sweep
        PSG_SetTone(0, p);
        PSG_SetVolume(0, 14);
        Halt(); Halt();
    }
    PSG_SetVolume(0, 0);
}

//=============================================================================
// MAIN
//=============================================================================

void main(void) {
    u8 cur_level = 0;
    u8 dir;
    bool undo_was = false;

    init_screen();
    sound_init();
    start_level(cur_level);

    while (1) {
        sound_update();

        dir = get_direction();
        if (dir) {
            i8 dx = 0, dy = 0;
            if (dir & JOY_INPUT_DIR_RIGHT) { dx =  1; g_player_dir = 0; }
            if (dir & JOY_INPUT_DIR_LEFT)  { dx = -1; g_player_dir = 1; }
            if (dir & JOY_INPUT_DIR_UP)    { dy = -1; g_player_dir = 2; }
            if (dir & JOY_INPUT_DIR_DOWN)  { dy =  1; g_player_dir = 3; }
            if (dx && dy) dx = 0;   // no diagonal moves

            if (try_move(dx, dy)) {
                g_step ^= 2;
                g_player_frame = g_step;   // walk pose 0 / 2
                g_idle_timer = IDLE_FRAMES;
                draw_player();
                draw_status();

                if (!g_boxes) {
                    hide_player();
                    win_flash();
                    cur_level++;
                    if (cur_level >= LEVEL_COUNT) cur_level = 0;
                    start_level(cur_level);
                }
            } else {
                draw_player();   // turn to face direction even if blocked
            }
        }

        if (g_idle_timer && !--g_idle_timer) {
            g_player_frame = 1;
            draw_player();
        }

        {
            bool undo_now = get_undo_pressed();
            if (undo_now && !undo_was) {
                undo_move();
                draw_player();
                draw_status();
            }
            undo_was = undo_now;
        }

        if (get_reset_pressed())
            start_level(cur_level);

        Halt();
    }
}
