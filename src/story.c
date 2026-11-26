// balkoban - story scenes: illustration (top 256x128) + Korean text box
//
// Screen during a scene (SCREEN 4, every cell has its own pattern):
//   rows  0-15  banks 0-1  illustration, loaded from ROM segment ILL_SEG0+
//   rows 16-23  bank 2     256x64 bitmap text box; glyphs are drawn into the
//                          pattern table pixel by pixel
// The game's tiles and font are reloaded by video_reload() afterwards.
#define STORY_TABLES
#include "balkoban.h"
#include "story.h"
#include "music.h"

#define VPOKE(addr, val)  VDP_Poke_16K((val), (u16)(addr))

#define BOX_PAT     0x1000u              // bank 2 pattern table
#define BOX_COL     (VRAM_CT0 + 0x1000u) // bank 2 colour table
#define BOX_X       12                   // left margin (px)
#define NAME_Y      2                    // speaker name, yellow
#define TEXT_Y      18                   // first text line
#define LINE_H      14
#define TYPE_FRAMES 2                    // frames per glyph while typing
#define PROMPT_ADDR (BOX_PAT + 7 * 256 + 30 * 8 + 1)   // "next page" mark

#define OP_BGM   0xF0
#define OP_ILL   0xF1
#define OP_PAGE  0xF2
#define OP_END   0xFD
#define OP_NL    0xFE
#define OP_WAIT  0xFF

u8 g_story_next;           // scene to play on STATE_STORY (0xFF = none)
static u16 s_seen;         // bit per scene

static u8 s_code[SCENE_MAX_BYTES];
static u8 s_buf[256];
static u8 s_glyph[GLYPH_ROWS * 2];
static u8 s_pal[32];
static const u8* s_pc;
static bool s_skip;        // B pressed: leave the scene
static bool s_from_gallery;   // scene started from the STORY menu
static u8 s_gallery_sel;

void story_init(void) {
#ifdef STORY_ALL_SEEN
    s_seen = 0xFFFF;
#else
    s_seen = 0;
#endif
    s_gallery_sel = 0;
    s_from_gallery = false;
    g_story_next = 0xFF;
}

bool story_seen(u8 scene) {
    return (s_seen & (1u << scene)) != 0;
}

//-----------------------------------------------------------------------------
// Palette fades (level 0 = black .. 8 = full)

static void set_fade(u8 level) {
    u8 i, tmp[32];
    for (i = 0; i < 32; i += 2) {
        u8 rb = s_pal[i], g = s_pal[i + 1];
        u8 r = (u8)(((rb >> 4) * level) >> 3);
        u8 b = (u8)(((rb & 7) * level) >> 3);
        tmp[i] = (u8)((r << 4) | b);
        tmp[i + 1] = (u8)((g * level) >> 3);
    }
    VDP_SetPalette(tmp);
}

static void fade(bool in) {
    u8 i;
    for (i = 0; i <= 8; i++) {
        set_fade(in ? i : (u8)(8 - i));
        Halt(); Halt();
    }
}

//-----------------------------------------------------------------------------
// Frame / input

// One frame; true if A was pressed. B skips the scene.
static bool frame(void) {
    Halt();
    ctrl_update();
    if (g_pressed & BTN_BACK) s_skip = true;
    return (g_pressed & BTN_OK) != 0;
}

//-----------------------------------------------------------------------------
// Illustration

static void load_ill(u8 i) {
    u8 seg = ILL_SEG0 + (i >> 1);
    const u8* src = g_ill_data[i];
    u16 k;
    for (k = 0; k < ILL_BYTES; k += 256) {
        seg_copy(seg, src + k, s_buf, 256);
        VDP_WriteVRAM_16K(s_buf, k < 4096 ? k : VRAM_CT0 + (k - 4096), 256);
    }
    seg_copy(STORY_SEG, g_ill_pal + (u16)i * 32, s_pal, 32);
}

//-----------------------------------------------------------------------------
// Text box

static void box_clear(void) {
    VDP_FillVRAM_16K(0, BOX_PAT, 2048);
}

static void box_colours(void) {
    u8 cy, l, i;
    for (cy = 0; cy < 8; cy++) {
        for (l = 0; l < 8; l++) {
            u8 py = (u8)(cy * 8 + l);
            u8 fg = (py >= NAME_Y && py < NAME_Y + GLYPH_ROWS) ? STORY_COL_NAME : STORY_COL_TEXT;
            s_buf[l] = (u8)((fg << 4) | STORY_COL_BG);
        }
        for (i = 8; i != 0; i++) s_buf[i] = s_buf[i & 7];   // 8..255
        VDP_WriteVRAM_16K(s_buf, BOX_COL + (u16)cy * 256, 256);
    }
}

// OR a glyph into the box bitmap at pixel (x, y); returns its advance
static u8 draw_glyph(u16 g, u8 x, u8 y) {
    u8 r, sh = x & 7;
    const u8* p = s_glyph;
    seg_copy(STORY_SEG, g_glyph_bits + g * (GLYPH_ROWS * 2), s_glyph, GLYPH_ROWS * 2);
    for (r = 0; r < GLYPH_ROWS; r++, p += 2) {
        u8 b0 = p[0], b1 = p[1];
        u8 py = y + r;
        u16 addr;
        u8 c;
        if (!(b0 | b1)) continue;
        addr = BOX_PAT + (u16)(py >> 3) * 256 + (x & 0xF8) + (py & 7);
        c = b0 >> sh;
        if (c) VPOKE(addr, VDP_Peek_16K(addr) | c);
        c = sh ? (u8)((b0 << (8 - sh)) | (b1 >> sh)) : b1;
        if (c) VPOKE(addr + 8, VDP_Peek_16K(addr + 8) | c);
        if (sh) {
            c = (u8)(b1 << (8 - sh));
            if (c) VPOKE(addr + 16, VDP_Peek_16K(addr + 16) | c);
        }
    }
    return g_glyph_width[g];
}

// Next glyph id at s_pc, or an opcode (>= 0xF0) as is
static u16 next_code(void) {
    u8 b = *s_pc++;
    if (b >= 0xE0 && b < 0xF0)
        return ((u16)(b & 0x0F) << 8) | *s_pc++;
    return b;
}

static void prompt(bool on) {
    VPOKE(PROMPT_ADDR,     on ? 0xF8 : 0);
    VPOKE(PROMPT_ADDR + 1, on ? 0x70 : 0);
    VPOKE(PROMPT_ADDR + 2, on ? 0x20 : 0);
}

// Show one page (s_pc just after OP_PAGE)
static void run_page(void) {
    u8 x = BOX_X, y = TEXT_Y, t;
    bool fast = false;
    u16 c;

    box_clear();
    while ((c = next_code()) != OP_NL)          // speaker name
        x += draw_glyph(c, x, NAME_Y);
    x = BOX_X;
    while ((c = next_code()) != OP_WAIT) {
        if (c == OP_NL) { x = BOX_X; y += LINE_H; continue; }
        x += draw_glyph(c, x, y);
        if (!fast)
            for (t = 0; t < TYPE_FRAMES; t++)
                if (frame()) fast = true;
        if (s_skip) return;
    }
    for (t = 0; ; t++) {                        // wait for A, blinking mark
        if ((t & 15) == 0) prompt(true);
        if ((t & 15) == 8) prompt(false);
        if (frame()) break;
        if (s_skip) return;
    }
    SFX_CURSOR();
}

//-----------------------------------------------------------------------------

static void screen_setup(void) {
    u8 row, i;
    sprite_hide();
    for (i = 0; i < 32; i++) s_pal[i] = 0;
    VDP_SetPalette(s_pal);                       // black while loading
    for (row = 0; row < SCR_H; row++) {
        for (i = 0; i < 32; i++) s_buf[i] = (u8)(((row & 7) << 5) | i);
        VDP_WriteVRAM_16K(s_buf, VRAM_NT + (u16)row * 32, 32);
    }
    box_clear();
    box_colours();
    VDP_FillVRAM_16K(0, 0, 4096);                // blank illustration
}

void story_play(u8 scene) {
    bool shown = false;   // an illustration is on screen (faded in)
    u8 op;

    s_seen |= 1u << scene;
    s_skip = false;
    ctrl_wait_release();
    screen_setup();
    seg_copy(STORY_SEG, g_scene_code + g_scene_offset[scene], s_code, g_scene_size[scene]);
    s_pc = s_code;

    while (!s_skip && (op = *s_pc++) != OP_END) {
        switch (op) {
        case OP_BGM:
            music_play(*s_pc++);
            break;
        case OP_ILL:
            if (shown) fade(false);
            box_clear();
            load_ill(*s_pc++);
            fade(true);
            shown = true;
            break;
        case OP_PAGE:
            if (!shown) { fade(true); shown = true; }
            run_page();
            break;
        }
    }
    fade(false);
    ctrl_wait_release();
    video_reload();
}

//-----------------------------------------------------------------------------
// STATE_STORY: play g_story_next, then credits after the ending

static void credits(void) {
    u16 t;
    cls();
    music_play(SONG_ENDING);
    print_big(9, 3, "THE END");
    print_center(8,  "HYEONJUN & HYEJI", true);
    print(3, 11, "GAME");   print(11, 11, "HONUX");
    print(3, 13, "TILES");  print(11, 13, "DANI MACCARI");
    print(3, 14, "CHARA");  print(11, 14, "ROUTE1RODENT");
    print(3, 15, "LEVELS"); print(11, 15, "JORDI DOMENECH ET AL.");
    print(3, 16, "FONT");   print(11, 16, "GALMURI BY QUIPLE");
    print_center(19, "THANK YOU FOR PLAYING!", true);
    for (t = 0; ; t++) {
        Halt();
        ctrl_update();
        if (t > 120 && (g_pressed & (BTN_OK | BTN_BACK))) break;
    }
    ctrl_wait_release();
}

u8 story_run(void) {
    u8 scene = g_story_next;
    g_story_next = 0xFF;
    if (scene < SCENE_COUNT) {
        story_play(scene);
        if (scene == SCENE_ENDING) credits();
    }
    if (s_from_gallery) return STATE_GALLERY;
    if (scene == SCENE_ENDING) {
        music_play(SONG_TITLE);
        return STATE_TITLE;
    }
    return STATE_SELECT;
}

//-----------------------------------------------------------------------------
// STATE_GALLERY: list of scenes; the ones seen (all with the cheat) replay

#define GAL_X  9
#define GAL_Y  4

static void gallery_line(u8 i, bool hi) {
    u8 y = GAL_Y + i;
    clear_row(y);
    put_char(GAL_X - 2, y, hi ? (u8)('>' + PAT_HILITE) : ' ');
    if (!story_seen(i) && !g_cheat) { print(GAL_X, y, "- - - - -"); return; }
    if (i == SCENE_PROLOGUE)    { (hi ? print_hi : print)(GAL_X, y, "PROLOGUE"); return; }
    if (i == SCENE_ENDING)      { (hi ? print_hi : print)(GAL_X, y, "ENDING"); return; }
    (hi ? print_hi : print)(GAL_X, y, "CHAPTER");
    print_num(GAL_X + 8, y, i, 2, hi);
}

u8 gallery_run(void) {
    u8 i, sel = s_gallery_sel;
    s_from_gallery = false;
    cls();
    print_center(1, "STORY", true);
    print_center(21, "A/SPACE:PLAY", false);
    print_center(22, "B/ESC:BACK", false);
    for (i = 0; i < SCENE_COUNT; i++) gallery_line(i, i == sel);
    if (music_current() != SONG_OPENING || !music_playing()) music_play(SONG_OPENING);
    ctrl_wait_release();
    while (1) {
        u8 old = sel;
        Halt();
        ctrl_update();
        if ((g_pressed & BTN_UP) && sel > 0)               sel--;
        if ((g_pressed & BTN_DOWN) && sel < SCENE_COUNT - 1) sel++;
        if (sel != old) {
            SFX_CURSOR();
            gallery_line(old, false);
            gallery_line(sel, true);
        }
        if ((g_pressed & BTN_OK) && (story_seen(sel) || g_cheat)) {
            s_gallery_sel = sel;
            s_from_gallery = true;
            g_story_next = sel;
            return STATE_STORY;
        }
        if (g_pressed & BTN_BACK) {
            s_gallery_sel = 0;
            music_play(SONG_TITLE);
            return STATE_TITLE;
        }
    }
}
