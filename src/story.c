// balkoban - story scenes: illustration + Korean text box in SCREEN 7
//
// Screen during a scene (SCREEN 7 = GRAPHIC6, 512x212, 4 bits per pixel,
// 256 bytes per line, page 0 at VRAM 0000h):
//   lines   0-151  illustration, copied from ROM segments ILL_SEG0+
//   lines 152-211  text box; text is drawn in 256-px units, one byte (two
//                  SCREEN 7 pixels of the same colour) per font pixel
// The game's SCREEN 4 setup is rebuilt by video_init() afterwards.
#define STORY_TABLES
#include "balkoban.h"
#include "story.h"
#include "music.h"

#define BOX_Y       ILL_LINES            // first line of the text box
#define BOX_LINES   (212 - ILL_LINES)
#define BOX_X       12                   // left margin (bytes = 256-px units)
#define NAME_Y      3                    // speaker name, yellow (box-relative)
#define TEXT_Y      19                   // first text line
#define LINE_H      14
#define TYPE_FRAMES 2                    // frames per glyph while typing
#define PROMPT_X    244                  // "next page" mark
#define PROMPT_Y    (BOX_Y + 52)
#define FILL(c)     ((u8)(((c) << 4) | (c)))
#define VA(x, y) ((u16)((u16)(y) << 8) + (x))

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
static bool s_play_all;       // story mode: scenes run back to back

void story_init(void) {
#ifdef STORY_ALL_SEEN
    s_seen = 0xFFFF;
#else
    s_seen = 0;
#endif
    s_gallery_sel = 0;
    s_from_gallery = false;
    s_play_all = false;
    g_story_next = 0xFF;
}

void story_mark_seen(u8 last) {
    s_seen |= (u16)((2u << last) - 1);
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
// Illustration: image i is ILL_BYTES long, stored from segment ILL_SEG0 on

static void load_ill(u8 i) {
    u32 off = (u32)i * ILL_BYTES;
    u16 v = 0, left = ILL_BYTES;
    VDP_EnableDisplay(false);
    while (left) {   // one run per ROM segment the image touches
        u16 in_seg = (u16)off & 0x3FFFu;
        u16 run = 0x4000u - in_seg;
        if (run > left) run = left;
        seg_to_vram(ILL_SEG0 + (u8)(off >> 14), (const u8*)(0x8000u + in_seg), v, run);
        off += run; v += run; left -= run;
    }
    VDP_EnableDisplay(true);
    seg_copy(STORY_SEG, g_ill_pal + (u16)i * 32, s_pal, 32);
}

//-----------------------------------------------------------------------------
// Text box

static void box_clear(void) {
    VDP_CommandHMMV(0, BOX_Y, 512, BOX_LINES, FILL(STORY_COL_BG));   // VDP hardware fill
    VDP_CommandWait();
}

// Draw a glyph at (x, y) (box-relative, 256-px units); returns its advance.
// Each row writes the glyph's full advance, so glyphs must go left to right.
static u8 draw_glyph(u16 g, u8 x, u8 y, u8 col) {
    u8 r, b, adv = g_glyph_width[g];
    u8 fg = FILL(col), bg = FILL(STORY_COL_BG);
    const u8* p = s_glyph;
    seg_copy(STORY_SEG, g_glyph_bits + g * (GLYPH_ROWS * 2), s_glyph, GLYPH_ROWS * 2);
    for (r = 0; r < GLYPH_ROWS; r++, p += 2) {
        u16 bits = ((u16)p[0] << 8) | p[1];
        if (!bits) continue;
        for (b = 0; b < adv; b++, bits <<= 1)
            s_buf[b] = (bits & 0x8000) ? fg : bg;
        VDP_WriteVRAM_128K(s_buf, VA(x, BOX_Y + y + r), 0, adv);
    }
    return adv;
}

// Next glyph id at s_pc, or an opcode as CODE(op). Opcodes get a 0xFF high
// byte so they never equal a two-byte glyph id (ids 0xF0-0xFF are real glyphs).
#define CODE(op) (0xFF00u | (op))
static u16 next_code(void) {
    u8 b = *s_pc++;
    if (b >= 0xE0 && b < 0xF0)
        return ((u16)(b & 0x0F) << 8) | *s_pc++;
    if (b >= 0xF0)
        return CODE(b);
    return b;
}

static void prompt(bool on) {
    static const u8 w[3] = { 5, 3, 1 };
    u8 r, i, c = on ? FILL(STORY_COL_TEXT) : FILL(STORY_COL_BG);
    for (r = 0; r < 3; r++)
        for (i = 0; i < w[r]; i++)
            VDP_Poke_128K(c, VA(PROMPT_X + r + i, PROMPT_Y + r), 0);
}

// Show one page (s_pc just after OP_PAGE)
static void run_page(void) {
    u8 x = BOX_X, y = TEXT_Y, t;
    bool fast = false;
    u16 c;

    box_clear();
    while ((c = next_code()) != CODE(OP_NL))        // speaker name
        x += draw_glyph(c, x, NAME_Y, STORY_COL_NAME);
    x = BOX_X;
    while ((c = next_code()) != CODE(OP_WAIT)) {
        if (c == CODE(OP_NL)) { x = BOX_X; y += LINE_H; continue; }
        x += draw_glyph(c, x, y, STORY_COL_TEXT);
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
    u8 i;
    for (i = 0; i < 32; i++) s_pal[i] = 0;
    VDP_SetPalette(s_pal);                       // black while switching
    VDP_SetMode(VDP_MODE_GRAPHIC6);
    VDP_SetLineCount(VDP_LINE_212);
    VDP_EnableSprite(false);
    VDP_SetColor(STORY_COL_BG);
    VDP_CommandHMMV(0, 0, 512, 212, FILL(STORY_COL_BG));
    VDP_CommandWait();
}

static void screen_restore(void) {
    VDP_SetLineCount(VDP_LINE_192);
    VDP_EnableSprite(true);
    video_init();
}

void story_play(u8 scene) {
    bool shown = false;   // an illustration is on screen (faded in)
    u8 op;

    if (!s_from_gallery) s_seen |= 1u << scene;   // story mode doesn't spoil the game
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
    screen_restore();
}

//-----------------------------------------------------------------------------
// STATE_STORY: play g_story_next, then credits after the ending

static void credits(void) {
    u16 t;
    cls();
    music_play(SONG_ENDING);
    print_big(9, 3, "THE END");
    print_center(8,  "NAMJU & SUYEONG", true);
    print(3, 11, "GAME");   print(11, 11, "HONUX");
    print(3, 12, "ART");    print(11, 12, "G.P. TEE");
    print(3, 13, "MUSIC");  print(11, 13, "C. LAUDE");
    print(3, 14, "TILES");  print(11, 14, "DANI MACCARI");
    print(3, 15, "CHARA");  print(11, 15, "ROUTE1RODENT");
    print(3, 16, "LEVELS"); print(11, 16, "JORDI DOMENECH ET AL.");
    print(3, 17, "FONT");   print(11, 17, "GALMURI BY QUIPLE");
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
        if (scene == SCENE_ENDING && !s_skip) credits();
    }
    if (s_play_all && !s_skip && scene < SCENE_ENDING) {   // story mode: next scene
        g_story_next = scene + 1;
        return STATE_STORY;
    }
    if (s_from_gallery) return STATE_GALLERY;
    if (scene == SCENE_ENDING) {
        music_play(SONG_TITLE);
        return STATE_TITLE;
    }
    return STATE_SELECT;
}

//-----------------------------------------------------------------------------
// STATE_GALLERY: story mode. Item 0 plays every scene in order (B stops),
// the others replay one scene. Watching here never marks scenes as seen.

#define GAL_X      9
#define GAL_Y      4
#define GAL_ITEMS  (SCENE_COUNT + 1)

static void gallery_line(u8 i, bool hi) {
    u8 y = GAL_Y + i + (i ? 1 : 0);   // blank row under "WATCH ALL"
    void (*pr)(u8, u8, const c8*) = hi ? print_hi : print;
    clear_row(y);
    put_char(GAL_X - 2, y, hi ? (u8)('>' + PAT_HILITE) : ' ');
    if (i == 0) { pr(GAL_X, y, "WATCH ALL"); return; }
    i--;
    if (i == SCENE_PROLOGUE) { pr(GAL_X, y, "PROLOGUE"); return; }
    if (i == SCENE_ENDING)   { pr(GAL_X, y, "ENDING"); return; }
    pr(GAL_X, y, "CHAPTER");
    print_num(GAL_X + 8, y, i, 2, hi);
}

u8 gallery_run(void) {
    u8 i, sel = s_gallery_sel;
    s_from_gallery = false;
    s_play_all = false;
    cls();
    print_center(1, "STORY MODE", true);
    print_center(21, "A/SPACE:PLAY  B/ESC:BACK", false);
    print_center(22, "IN A SCENE  B/ESC:STOP", false);
    for (i = 0; i < GAL_ITEMS; i++) gallery_line(i, i == sel);
    if (music_current() != SONG_OPENING || !music_playing()) music_play(SONG_OPENING);
    ctrl_wait_release();
    while (1) {
        u8 old = sel;
        Halt();
        ctrl_update();
        if ((g_pressed & BTN_UP) && sel > 0)             sel--;
        if ((g_pressed & BTN_DOWN) && sel < GAL_ITEMS - 1) sel++;
        if (sel != old) {
            SFX_CURSOR();
            gallery_line(old, false);
            gallery_line(sel, true);
        }
        if (g_pressed & BTN_OK) {
            SFX_OK();
            s_gallery_sel = sel;
            s_from_gallery = true;
            s_play_all = (sel == 0);
            g_story_next = sel ? sel - 1 : SCENE_PROLOGUE;
            return STATE_STORY;
        }
        if (g_pressed & BTN_BACK) {
            s_gallery_sel = 0;
            music_play(SONG_TITLE);
            return STATE_TITLE;
        }
    }
}
