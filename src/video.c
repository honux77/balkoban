// balkoban - VDP setup, text, metatiles, player sprite
#include "balkoban.h"

#define VPOKE(addr, val)  VDP_Poke_16K((val), (u16)(addr))

static u8 s_spr_shown;   // dir*FRAMES+frame currently in SCT (0xFF = none)
static u8 s_chr;         // character whose frames are in the sprite pattern table
static u8 s_big_next;    // next free pattern for print_big

// Write one 8-byte pattern + 8-byte colour into the same slot of all 3 banks
static void set_pattern(u8 pat, const u8* bits, const u8* cols) {
    u8 bank;
    u16 off = (u16)pat * 8;
    for (bank = 0; bank < 3; bank++) {
        u16 b = (u16)bank << 11;
        VDP_WriteVRAM_16K(bits, b + off, 8);
        VDP_WriteVRAM_16K(cols, VRAM_CT0 + b + off, 8);
    }
}

static void load_font(void) {
    const u8* font = (const u8*)g_CGTABL;   // BIOS font in page 0
    u8 white[8], yellow[8], i, c;
    for (i = 0; i < 8; i++) {
        white[i]  = (u8)((COL_WHITE << 4) | COL_BLACK);
        yellow[i] = (u8)((COL_YELLOW << 4) | COL_BLACK);
    }
    for (c = 32; c < 96; c++) {
        set_pattern(c,              font + (u16)c * 8, white);
        set_pattern(c + PAT_HILITE, font + (u16)c * 8, yellow);
    }
}

// Game tiles, font and palette (also restores the screen after a story scene)
void video_reload(void) {
    u8 bank;
    VDP_FillVRAM_16K(PAT_BLANK, VRAM_NT, (u16)SCR_W * SCR_H);
    for (bank = 0; bank < 3; bank++) {
        u16 b = (u16)bank << 11;
        VDP_WriteVRAM_16K(g_tile_pat, b, GFX_TILE_COUNT * 32);
        VDP_WriteVRAM_16K(g_tile_col, VRAM_CT0 + b, GFX_TILE_COUNT * 32);
    }
    load_font();
    VDP_SetPalette(g_palette);
}

void video_init(void) {
    u8 i;
    VDP_SetMode(VDP_MODE_GRAPHIC3);
    VDP_ResetVRAMAddrMSB();   // R#14 = 0; all VRAM access below uses 16K functions
    VDP_SetColor(COL_BLACK);
    VDP_SetSpriteFlag(VDP_SPRITE_SIZE_16);
    video_reload();

    s_chr = 0xFF;
    sprite_character(0);
    // crate sprite right after the player frames; its colours never change
    VDP_WriteVRAM_16K(g_box_spr_pat, VRAM_SPT + sizeof(g_spr_pat[0]), sizeof(g_box_spr_pat));
    VDP_WriteVRAM_16K(g_box_spr_col, VRAM_SCT + GFX_SPR_LAYERS * 16, sizeof(g_box_spr_col));
    for (i = 0; i < 32; i++)
        VPOKE(VRAM_SAT + (u16)i * 4, 0xD8);   // 216 = end of sprite list
    s_spr_shown = 0xFF;
    cls();
}

void cls(void) {
    VDP_FillVRAM_16K(PAT_BLANK, VRAM_NT, (u16)SCR_W * SCR_H);
    sprite_hide();
    sprite_penguin_hide();
    s_big_next = PAT_BIG;
}

void put_char(u8 x, u8 y, u8 pat) {
    VPOKE(VRAM_NT + (u16)y * 32 + x, pat);
}

static void print_add(u8 x, u8 y, const c8* str, u8 add) {
    u16 addr = VRAM_NT + (u16)y * 32 + x;
    while (*str) {
        u8 c = (u8)*str++;
        if (c >= 'a' && c <= 'z') c -= 32;
        if (c < 32 || c >= 96) c = '?';
        VPOKE(addr++, c + add);
    }
}

void print(u8 x, u8 y, const c8* str)    { print_add(x, y, str, 0); }
void print_hi(u8 x, u8 y, const c8* str) { print_add(x, y, str, PAT_HILITE); }

void print_center(u8 y, const c8* str, bool hi) {
    u8 len = 0;
    while (str[len]) len++;
    print_add((u8)(SCR_W - len) >> 1, y, str, hi ? PAT_HILITE : 0);
}

void print_num(u8 x, u8 y, u16 val, u8 digits, bool hi) {
    c8 buf[6];
    u8 i;
    buf[digits] = 0;
    for (i = digits; i--;) {
        buf[i] = (c8)('0' + (u8)(val % 10));
        val /= 10;
    }
    print_add(x, y, buf, hi ? PAT_HILITE : 0);
}

void clear_row(u8 y) {
    VDP_FillVRAM_16K(PAT_BLANK, VRAM_NT + (u16)y * 32, 32);
}

void put_metatile(u8 x, u8 y, u8 tile) {
    u8 p = tile << 2;
    u16 addr = VRAM_NT + (u16)y * 32 + x;
    VPOKE(addr,      p);
    VPOKE(addr + 1,  p + 1);
    VPOKE(addr + 32, p + 2);
    VPOKE(addr + 33, p + 3);
}

// Double every bit of a nibble: 0b1011 -> 0b11001111
static u8 widen(u8 n) {
    u8 r = 0, i;
    for (i = 0; i < 4; i++)
        if (n & (1 << i)) r |= (u8)(3 << (i * 2));
    return r;
}

// Letters drawn at 2x scale from the BIOS font, yellow fading to orange.
// Each letter consumes 4 patterns from PAT_BIG (8 letters max per screen).
void print_big(u8 x, u8 y, const c8* str) {
    const u8* font = (const u8*)g_CGTABL;
    u8 bits[8], cols[8], i, q;
    while (*str && s_big_next) {
        const u8* g = font + (u16)(u8)*str++ * 8;
        for (q = 0; q < 4; q++) {           // TL, TR, BL, BR
            for (i = 0; i < 8; i++) {
                u8 row = g[(q >> 1) * 4 + (i >> 1)];
                bits[i] = widen((q & 1) ? (row & 0x0F) : (row >> 4));
                cols[i] = (u8)((((q >> 1) * 8 + i) < 9 ? COL_YELLOW : COL_ORANGE) << 4 | COL_BLACK);
            }
            set_pattern(s_big_next + q, bits, cols);
        }
        put_char(x,     y,     s_big_next);
        put_char(x + 1, y,     s_big_next + 1);
        put_char(x,     y + 1, s_big_next + 2);
        put_char(x + 1, y + 1, s_big_next + 3);
        s_big_next += 4;   // wraps to 0 after 255 -> loop stops
        x += 2;
    }
}

// Load one character's 36 frame patterns (the table only fits one at a time)
void sprite_character(u8 c) {
    if (c == s_chr) return;
    s_chr = c;
    VDP_WriteVRAM_16K(g_spr_pat[c], VRAM_SPT, sizeof(g_spr_pat[0]));
    s_spr_shown = 0xFF;               // colours must be reloaded too
}

void sprite_player(u8 x, u8 y, u8 dir, u8 frame) {
    u8 i;
    u8 anim = dir * GFX_SPR_FRAMES + frame;
    u16 sat = VRAM_SAT;
    if (anim != s_spr_shown) {   // per-line colours only change with the frame
        VDP_WriteVRAM_16K(g_spr_col[s_chr] + (u16)anim * (GFX_SPR_LAYERS * 16),
                          VRAM_SCT, GFX_SPR_LAYERS * 16);
        s_spr_shown = anim;
    }
    for (i = 0; i < GFX_SPR_LAYERS; i++) {
        VPOKE(sat++, (u8)(y - 1));   // VDP draws sprites one line lower
        VPOKE(sat++, x);
        VPOKE(sat++, (u8)((anim * GFX_SPR_LAYERS + i) << 2));
        VPOKE(sat++, 0);
    }
}

void sprite_hide(void) {
    VPOKE(VRAM_SAT, 0xD8);
}

// Crate sprite = SAT entries 3..5 (after the player's three)
#define BOX_SPR_PAT  (sizeof(g_spr_pat[0]) / 32)   // first 16x16 pattern of the crate

void sprite_box(u8 x, u8 y) {
    u8 i;
    u16 sat = VRAM_SAT + GFX_SPR_LAYERS * 4;
    for (i = 0; i < 3; i++) {
        VPOKE(sat++, (u8)(y - 1));
        VPOKE(sat++, x);
        VPOKE(sat++, (u8)((BOX_SPR_PAT + i) << 2));
        VPOKE(sat++, 0);
    }
    VPOKE(sat, 0xD8);   // end of sprite list
}

void sprite_box_hide(void) {
    VPOKE(VRAM_SAT + GFX_SPR_LAYERS * 4, 0xD8);
}

// Title-screen penguin (shown once the hidden code is entered). It borrows
// the crate's SAT entries 3..5 and their colour lines, and takes the three
// 16x16 patterns after the crate. Layers: body, white, orange.
#define PENGUIN_PAT  (BOX_SPR_PAT + 3)
static const u8 s_penguin_pat[96] = {
    // body
    0x03, 0x0F, 0x19, 0x19, 0x3E, 0x3C, 0x38, 0x70, 0xE0, 0xD0, 0x90, 0x10, 0x18, 0x0C, 0x00, 0x00,
    0xC0, 0xF0, 0x98, 0x98, 0x7C, 0x3C, 0x1C, 0x0E, 0x07, 0x0B, 0x09, 0x08, 0x18, 0x30, 0x00, 0x00,
    // white
    0x00, 0x00, 0x06, 0x04, 0x00, 0x00, 0x07, 0x0F, 0x1F, 0x0F, 0x0F, 0x0F, 0x07, 0x03, 0x00, 0x00,
    0x00, 0x00, 0x60, 0x40, 0x00, 0x00, 0xE0, 0xF0, 0xF8, 0xF0, 0xF0, 0xF0, 0xE0, 0xC0, 0x00, 0x00,
    // orange
    0x00, 0x00, 0x00, 0x00, 0x01, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x0E, 0x1E,
    0x00, 0x00, 0x00, 0x00, 0x80, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x70, 0x78,
};
static const u8 s_penguin_col[3] = { 2, COL_WHITE, COL_ORANGE };   // 2 = slate blue
static bool s_penguin;

void sprite_penguin(u8 x, u8 y) {
    u8 i;
    u16 sat = VRAM_SAT + GFX_SPR_LAYERS * 4;
    VDP_WriteVRAM_16K(s_penguin_pat, VRAM_SPT + PENGUIN_PAT * 32, sizeof(s_penguin_pat));
    for (i = 0; i < 3; i++) {
        VDP_FillVRAM_16K(s_penguin_col[i], VRAM_SCT + (GFX_SPR_LAYERS + i) * 16, 16);
        VPOKE(sat++, (u8)(y - 1));
        VPOKE(sat++, x);
        VPOKE(sat++, (u8)((PENGUIN_PAT + i) << 2));
        VPOKE(sat++, 0);
    }
    VPOKE(sat, 0xD8);
    s_penguin = true;
}

void sprite_penguin_hide(void) {
    if (!s_penguin) return;
    s_penguin = false;
    sprite_box_hide();
    VDP_WriteVRAM_16K(g_box_spr_col, VRAM_SCT + GFX_SPR_LAYERS * 16, sizeof(g_box_spr_col));
}

//-----------------------------------------------------------------------------
// Palette helpers (MSX2)

void palette_set(u8 idx, u16 rgb) {
    VDP_SetPaletteEntry(idx, rgb);
}

void palette_restore(u8 idx) {
    palette_set(idx, ((u16)g_palette[idx * 2 + 1] << 8) | g_palette[idx * 2]);
}

void floor_theme(u8 theme) {
    const u16* t = g_floor_theme[theme % FLOOR_THEMES];
    palette_set(PAL_FLOOR0, t[0]);
    palette_set(PAL_FLOOR1, t[1]);
    palette_set(PAL_FLOOR2, t[2]);
}
