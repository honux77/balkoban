// balkoban - MSX2 Sokoban by Honux
// MSXgl / SCREEN 4 (GRAPHIC3) / ROM_32K

#include "msxgl.h"
#include "psg.h"
#include "levels.h"

//=============================================================================
// CONSTANTS
//=============================================================================

#define TILE_EMPTY    0
#define TILE_WALL     1
#define TILE_BOX      2
#define TILE_GOAL     3
#define TILE_BOX_GOAL 4
#define TILE_FLOOR    5
#define TILE_DIGIT0   16   // digit '0' pattern index; 1-9 follow

#define SCR_W         32
#define SCR_H         24

#define MAX_W         28
#define MAX_H         20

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
#define INPUT_REPEAT  5

#define UNDO_MAX      250

// Win flash timing
#define WIN_FLASH     45  // ~0.75 sec

//=============================================================================
// DATA TYPES
//=============================================================================

typedef struct {
    u8 px, py;    // player position before move
    i8 bx, by;   // box position before push (-1 = no push)
    i8 bc_delta; // change to g_boxes this move
} UndoEntry;

//=============================================================================
// GRAPHICS DATA (ROM)
//=============================================================================

// Tile pixel patterns (8 bytes each)
const u8 g_tile_pat[6][8] = {
    // 0: EMPTY (outside - invisible)
    { 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00 },
    // 1: WALL (brick - horizontal mortar rows, alternating brick joints)
    { 0xFF, 0x88, 0x88, 0xFF, 0x11, 0x11, 0x11, 0xFF },
    // 2: BOX (wooden crate with X-brace)
    { 0xFF, 0x81, 0xC3, 0xA5, 0xA5, 0xC3, 0x81, 0xFF },
    // 3: GOAL (diamond ring target)
    { 0x18, 0x3C, 0x66, 0xC3, 0xC3, 0x66, 0x3C, 0x18 },
    // 4: BOX_GOAL (crate placed on target)
    { 0xFF, 0x81, 0xC3, 0xA5, 0xA5, 0xC3, 0x81, 0xFF },
    // 5: FLOOR (faint corner dots)
    { 0x00, 0x00, 0x10, 0x00, 0x00, 0x00, 0x01, 0x00 },
};

// Tile per-line colors: high nibble = FG (bit=1), low nibble = BG (bit=0)
// MSX2 colors: 1=black 3=ltgreen 4=dkblue 5=ltblue 6=dkred 7=cyan
//              9=ltred 10=dkyellow 11=ltyellow 12=dkgreen 14=gray 15=white
const u8 g_tile_cols[6][8] = {
    // 0: EMPTY - all black
    { 0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x11 },
    // 1: WALL - gray mortar rows, gray joints / dkred brick body
    { 0xEE, 0xE6, 0xE6, 0xEE, 0xE6, 0xE6, 0xE6, 0xEE },
    // 2: BOX - white top highlight, ltyellow/dkyellow body, shadow bottom
    { 0xFA, 0xBA, 0xBA, 0xBA, 0xBA, 0xBA, 0xA1, 0xA1 },
    // 3: GOAL - cyan on black (bright target)
    { 0x71, 0x71, 0x71, 0x71, 0x71, 0x71, 0x71, 0x71 },
    // 4: BOX_GOAL - white top, ltgreen/dkgreen body, shadow bottom
    { 0xFC, 0x3C, 0x3C, 0x3C, 0x3C, 0x3C, 0xC1, 0xC1 },
    // 5: FLOOR - gray dots on black
    { 0x11, 0x11, 0xE1, 0x11, 0x11, 0x11, 0xE1, 0x11 },
};

// Digit patterns 0-9 (8x8 bitmap font)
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

// Letter patterns for "LV" status indicator
const u8 g_letter_L[8] = { 0x60, 0x60, 0x60, 0x60, 0x60, 0x60, 0x7E, 0x00 };
const u8 g_letter_V[8] = { 0x66, 0x66, 0x66, 0x66, 0x3C, 0x18, 0x18, 0x00 };
const u8 g_letter_M[8] = { 0xC3, 0xE7, 0xFF, 0xDB, 0xC3, 0xC3, 0xC3, 0x00 };
const u8 g_letter_V2[8]= { 0x66, 0x66, 0x66, 0x66, 0x3C, 0x18, 0x18, 0x00 };
const u8 g_letter_S[8] = { 0x3C, 0x66, 0x60, 0x3C, 0x06, 0x66, 0x3C, 0x00 };
const u8 g_letter_T[8] = { 0xFF, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00 };
const u8 g_letter_A[8] = { 0x18, 0x3C, 0x66, 0x7E, 0x66, 0x66, 0x66, 0x00 };
const u8 g_letter_R[8] = { 0x7C, 0x66, 0x66, 0x7C, 0x6C, 0x66, 0x66, 0x00 };
const u8 g_letter_E[8] = { 0x7E, 0x60, 0x60, 0x78, 0x60, 0x60, 0x7E, 0x00 };

// Pattern index assignments
#define PAT_L   26
#define PAT_V   27
#define PAT_M   28
#define PAT_S   29
#define PAT_T   30
#define PAT_A   31

// Player sprite patterns (8x8, 2-layer directional)
// Indices 0-3: face detail (right, left, up, down)
// Index 4: full body shape (drawn below detail layer)
const u8 g_spr_pat[5][8] = {
    { 0x00, 0x00, 0x06, 0x0E, 0x00, 0x00, 0x00, 0x00 }, // 0: face right
    { 0x00, 0x00, 0x60, 0x70, 0x00, 0x00, 0x00, 0x00 }, // 1: face left
    { 0x00, 0x18, 0x18, 0x00, 0x00, 0x00, 0x00, 0x00 }, // 2: face up
    { 0x00, 0x00, 0x00, 0x24, 0x18, 0x00, 0x00, 0x00 }, // 3: face down
    { 0x3C, 0x7E, 0x7E, 0x7E, 0x3C, 0xFF, 0x3C, 0x66 }, // 4: body
};

// SCT for detail sprite (sprite 0): black face marks on active rows
const u8 g_spr_detail_col[16] = {
    0x00, 0x01, 0x01, 0x01, 0x01, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

// SCT for body sprite (sprite 1): ltred head, ltblue shirt, dkred legs
const u8 g_spr_body_col[16] = {
    0x09, 0x09, 0x09, 0x05, 0x05, 0x05, 0x06, 0x06,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
};

//=============================================================================
// GAME STATE (RAM)
//=============================================================================

u8  g_map[MAX_H][MAX_W];
u8  g_map_w, g_map_h;
u8  g_off_x, g_off_y;
u8  g_px, g_py;
u8  g_boxes;
u8  g_level;
u16 g_moves;
UndoEntry g_undo[UNDO_MAX];
u8  g_undo_count;

u8  g_sound_timer;
u8  g_input_timer;
u8  g_last_dir;    // JOY_INPUT_DIR_xxx bit mask of last direction
u8  g_player_dir;  // 0=right 1=left 2=up 3=down (sprite pattern index)

//=============================================================================
// VDP HELPERS
//=============================================================================

// Direct VRAM write (16-bit address space, MSX2 first 16KB)
#define VPOKE(addr, val)  VDP_Poke_16K((val), (u16)(addr))

// Write tile index at screen position (sx, sy)
#define NT_POKE(sx, sy, t) VPOKE(VRAM_NT + (u16)(sy) * 32 + (sx), (t))

//=============================================================================
// GFX INIT
//=============================================================================

void load_all_patterns(void) {
    u8 t, bank;
    static const u8 letter_col[8] = { 0xA1,0xA1,0xA1,0xA1,0xA1,0xA1,0xA1,0xA1 };
    static const u8 digit_col[8]  = { 0xF1,0xF1,0xF1,0xF1,0xF1,0xF1,0xF1,0xF1 };
    u16 pt_bases[3] = { VRAM_PT0, VRAM_PT1, VRAM_PT2 };
    u16 ct_bases[3] = { VRAM_CT0, VRAM_CT1, VRAM_CT2 };

    for (bank = 0; bank < 3; bank++) {
        // Game tiles 0-5: pattern + per-line colors
        for (t = 0; t < 6; t++) {
            VDP_WriteVRAM_16K(g_tile_pat[t],  pt_bases[bank] + (u16)t * 8, 8);
            VDP_WriteVRAM_16K(g_tile_cols[t], ct_bases[bank] + (u16)t * 8, 8);
        }
        // Digits 0-9 at TILE_DIGIT0
        for (t = 0; t < 10; t++) {
            VDP_WriteVRAM_16K(g_digit_pat[t],
                              pt_bases[bank] + (u16)(TILE_DIGIT0 + t) * 8, 8);
            VDP_WriteVRAM_16K(digit_col,
                              ct_bases[bank] + (u16)(TILE_DIGIT0 + t) * 8, 8);
        }
        // Letters L,V,M,S,T,A
        VDP_WriteVRAM_16K(g_letter_L, pt_bases[bank] + (u16)PAT_L * 8, 8);
        VDP_WriteVRAM_16K(g_letter_V, pt_bases[bank] + (u16)PAT_V * 8, 8);
        VDP_WriteVRAM_16K(g_letter_M, pt_bases[bank] + (u16)PAT_M * 8, 8);
        VDP_WriteVRAM_16K(g_letter_S, pt_bases[bank] + (u16)PAT_S * 8, 8);
        VDP_WriteVRAM_16K(g_letter_T, pt_bases[bank] + (u16)PAT_T * 8, 8);
        VDP_WriteVRAM_16K(g_letter_A, pt_bases[bank] + (u16)PAT_A * 8, 8);
        for (t = PAT_L; t <= PAT_A; t++)
            VDP_WriteVRAM_16K(letter_col, ct_bases[bank] + (u16)t * 8, 8);
    }
}

void load_sprite(void) {
    u8 i;
    // 5 patterns: 0-3 = face directions, 4 = body
    for (i = 0; i < 5; i++)
        VDP_WriteVRAM_16K(g_spr_pat[i], VRAM_SPT + (u16)i * 8, 8);
    // SCT: sprite 0 = face detail, sprite 1 = body
    VDP_WriteVRAM_16K(g_spr_detail_col, VRAM_SCT + 0 * 16, 16);
    VDP_WriteVRAM_16K(g_spr_body_col,   VRAM_SCT + 1 * 16, 16);
    // Hide all sprites
    for (i = 0; i < 32; i++)
        VPOKE(VRAM_SAT + (u16)i * 4, 0xD0);
}

void init_screen(void) {
    VDP_SetMode(VDP_MODE_GRAPHIC3);
    VDP_SetColor(1);  // backdrop = black
    VDP_SetSpriteFlag(VDP_SPRITE_SIZE_8);
    VDP_FillVRAM_16K(TILE_EMPTY, VRAM_NT, (u16)SCR_W * SCR_H);
    load_all_patterns();
    load_sprite();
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
    u8 px   = *src++;
    u8 py   = *src++;
    u8 boxes= *src++;
    u8 x, y, val;

    g_map_w    = w;
    g_map_h    = h;
    g_px       = px;
    g_py       = py;
    g_boxes    = boxes;
    g_off_x    = (SCR_W - w) >> 1;
    g_off_y    = (SCR_H - 2 - h) >> 1;  // leave bottom 2 rows for status
    g_moves    = 0;
    g_undo_count = 0;
    g_level    = idx;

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
    NT_POKE(g_off_x + cx, g_off_y + cy, g_map[cy][cx]);
}

void draw_level(void) {
    u8 x, y;
    VDP_FillVRAM_16K(TILE_EMPTY, VRAM_NT, (u16)SCR_W * SCR_H);
    for (y = 0; y < g_map_h; y++)
        for (x = 0; x < g_map_w; x++)
            draw_tile_at(x, y);
}

// Write a number at screen position (sx, sy), right-aligned up to 'digits' wide
void draw_number(u8 sx, u8 sy, u16 val, u8 digits) {
    u8 buf[5];
    u8 i;
    for (i = digits; i--;) {
        buf[i] = TILE_DIGIT0 + (u8)(val % 10);
        val /= 10;
    }
    for (i = 0; i < digits; i++)
        NT_POKE(sx + i, sy, buf[i]);
}

void draw_status(void) {
    u8 sy = SCR_H - 2;
    // "LV " + 3-digit level number (1-based)
    NT_POKE(1,  sy, PAT_L);
    NT_POKE(2,  sy, PAT_V);
    draw_number(4, sy, (u16)g_level + 1, 3);
    // "MV " + 5-digit move count
    NT_POKE(10, sy, PAT_M);
    NT_POKE(11, sy, PAT_V);
    draw_number(13, sy, g_moves, 5);
}

void draw_player(void) {
    // Pixel position: cell(off_x + px, off_y + py) * 8
    // MSX sprite Y = pixel_row - 1
    u8 sx = (u8)((g_off_x + g_px) << 3);
    u8 sy = (u8)(((g_off_y + g_py) << 3) - 1);
    // Sprite 0: face detail (direction pattern 0-3)
    VPOKE(VRAM_SAT + 0*4 + 0, sy);
    VPOKE(VRAM_SAT + 0*4 + 1, sx);
    VPOKE(VRAM_SAT + 0*4 + 2, g_player_dir);
    VPOKE(VRAM_SAT + 0*4 + 3, 0);
    // Sprite 1: body (pattern 4)
    VPOKE(VRAM_SAT + 1*4 + 0, sy);
    VPOKE(VRAM_SAT + 1*4 + 1, sx);
    VPOKE(VRAM_SAT + 1*4 + 2, 4);
    VPOKE(VRAM_SAT + 1*4 + 3, 0);
}

void hide_player(void) {
    VPOKE(VRAM_SAT + 0*4, 0xD0);
    VPOKE(VRAM_SAT + 1*4, 0xD0);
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

    if (dest == TILE_EMPTY || dest == TILE_WALL) return false;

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
        sound_play(200, 10, 5); // thud for push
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
        u8 cur_box   = g_map[by2][bx2];
        u8 orig_under= g_map[e->by][e->bx];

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

void reset_level(void) {
    load_level(g_level);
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
    u8 jdir = JOY_GET_DIR(joy); // bit mask of pressed directions
    bool up    = (jdir & JOY_INPUT_DIR_UP)    || Keyboard_IsKeyPressed(KEY_UP);
    bool down  = (jdir & JOY_INPUT_DIR_DOWN)  || Keyboard_IsKeyPressed(KEY_DOWN);
    bool left  = (jdir & JOY_INPUT_DIR_LEFT)  || Keyboard_IsKeyPressed(KEY_LEFT);
    bool right = (jdir & JOY_INPUT_DIR_RIGHT) || Keyboard_IsKeyPressed(KEY_RIGHT);

    u8 dir = 0;
    if (up)    dir |= JOY_INPUT_DIR_UP;
    if (down)  dir |= JOY_INPUT_DIR_DOWN;
    if (left)  dir |= JOY_INPUT_DIR_LEFT;
    if (right) dir |= JOY_INPUT_DIR_RIGHT;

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
        return 0;  // still in delay
    }
    g_input_timer = INPUT_REPEAT;
    return dir;
}

// Returns true if action button pressed (joystick trigger or Space)
bool get_action_pressed(void) {
    u8 joy = Joystick_Read(JOY_PORT_1);
    return JOY_GET_A(joy) || Keyboard_IsKeyPressed(KEY_SPACE);
}

bool get_undo_pressed(void) {
    u8 joy = Joystick_Read(JOY_PORT_1);
    return JOY_GET_B(joy) || Keyboard_IsKeyPressed(KEY_BACK);
}

bool get_reset_pressed(void) {
    return Keyboard_IsKeyPressed(KEY_ESC)  ||
           Keyboard_IsKeyPressed(KEY_F1);
}

//=============================================================================
// WIN SEQUENCE
//=============================================================================

void win_flash(void) {
    u8 i;
    // Flash all boxes briefly as box_goal, then advance
    for (i = 0; i < WIN_FLASH; i++) {
        sound_update();
        Halt();
    }
    // Short ascending sweep
    {
        u16 p;
        for (p = 200; p >= 20; p -= 10) {
            PSG_SetTone(0, p);
            PSG_SetVolume(0, 14);
            Halt(); Halt();
        }
        PSG_SetVolume(0, 0);
    }
}

//=============================================================================
// MAIN
//=============================================================================

void main(void) {
    u8 cur_level = 0;
    u8 dir;

    init_screen();
    sound_init();

    load_level(cur_level);
    draw_level();
    draw_status();
    draw_player();

    while (1) {
        sound_update();

        // Input
        dir = get_direction();

        if (dir) {
            i8 dx = 0, dy = 0;
            if (dir & JOY_INPUT_DIR_RIGHT) { dx =  1; g_player_dir = 0; }
            if (dir & JOY_INPUT_DIR_LEFT)  { dx = -1; g_player_dir = 1; }
            if (dir & JOY_INPUT_DIR_UP)    { dy = -1; g_player_dir = 2; }
            if (dir & JOY_INPUT_DIR_DOWN)  { dy =  1; g_player_dir = 3; }
            draw_player();  // turn to face direction even if blocked
            if (try_move(dx, dy)) {
                draw_player();
                draw_status();

                if (!g_boxes) {
                    // Level cleared!
                    hide_player();
                    win_flash();

                    cur_level++;
                    if (cur_level >= LEVEL_COUNT) cur_level = 0;

                    load_level(cur_level);
                    draw_level();
                    draw_status();
                    draw_player();
                }
            }
        }

        {
            static bool undo_was = false;
            bool undo_now = get_undo_pressed();
            if (undo_now && !undo_was) {
                undo_move();
                draw_player();
                draw_status();
            }
            undo_was = undo_now;
        }

        if (get_reset_pressed()) {
            reset_level();
        }

        Halt();
    }
}
