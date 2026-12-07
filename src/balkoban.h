// balkoban - shared declarations
//
// NOTE: the MSXgl ROM startup does not clear RAM. Static/global variables
// start with garbage, so every module must initialise its own state.
#pragma once

#include "msxgl.h"
#include "levels.h"
#include "gfx.h"

//=============================================================================
// SCREEN LAYOUT / VRAM (SCREEN 4 = GRAPHIC3)
//=============================================================================

#define SCR_W         32
#define SCR_H         24
#define STATUS_ROW    (SCR_H - 2)   // two text rows at the bottom while playing

#define VRAM_NT       0x1800u   // name table (32x24)
#define VRAM_CT0      0x2000u   // colour table bank 0 (banks at +0x800)
#define VRAM_SAT      0x1E00u   // sprite attribute table
#define VRAM_SCT      0x1C00u   // sprite colour table (SAT - 0x200)
#define VRAM_SPT      0x3800u   // sprite pattern table

// Pattern index layout (identical in all three banks)
//   0..27    game tiles, tile t = t*4 + quadrant (TL,TR,BL,BR)
//   32..95   font, ASCII 32..95, white
//   160..223 font, ASCII 32..95, yellow  (ASCII + 128)
//   224..255 double-size title letters
#define PAT_BLANK     0         // TILE_EMPTY quadrant = solid black
#define PAT_HILITE    128       // add to ASCII for yellow text
#define PAT_BIG       224

//=============================================================================
// MAP CELLS (must match tools/map2c.py and TILES order in tools/gfx2msx.py)
//=============================================================================

#define TILE_EMPTY    0
#define TILE_WALL     1
#define TILE_BOX      2
#define TILE_GOAL     3
#define TILE_BOX_GOAL 4
#define TILE_FLOOR    5
#define TILE_WALL_TOP 6

#define MAX_W         16
#define MAX_H         11

// Player sprite directions (sprite sheet order)
#define DIR_RIGHT     0
#define DIR_LEFT      1
#define DIR_UP        2
#define DIR_DOWN      3

//=============================================================================
// video.c
//=============================================================================

void video_init(void);
void video_reload(void);                          // tiles, font, palette (SCREEN 4)
void cls(void);
void put_char(u8 x, u8 y, u8 pat);
void print(u8 x, u8 y, const c8* str);          // white
void print_hi(u8 x, u8 y, const c8* str);       // yellow
void print_center(u8 y, const c8* str, bool hi);
void print_num(u8 x, u8 y, u16 val, u8 digits, bool hi);
void clear_row(u8 y);
void put_metatile(u8 x, u8 y, u8 tile);          // x,y in 8x8 char cells
void print_big(u8 x, u8 y, const c8* str);       // 2x2 char letters (title)
void sprite_character(u8 c);                      // 0 = boy, 1 = girl
void sprite_player(u8 x, u8 y, u8 dir, u8 frame); // x,y in pixels
void sprite_hide(void);
void sprite_box(u8 x, u8 y);                     // sliding crate, pixels
void sprite_box_hide(void);
void sprite_penguin(u8 x, u8 y);                 // title penguin (hidden code)
void sprite_penguin_hide(void);
void palette_set(u8 idx, u16 rgb);               // RGB16: 0x0GRB (3 bits each)
void palette_restore(u8 idx);
void floor_theme(u8 theme);                      // recolour the floor shades

//=============================================================================
// ctrl.c - input
//=============================================================================

#define BTN_UP     0x01
#define BTN_DOWN   0x02
#define BTN_LEFT   0x04
#define BTN_RIGHT  0x08
#define BTN_A      0x10   // trigger A, Space, Return   play: undo   menus: confirm
#define BTN_B      0x20   // trigger B, Esc, M          play: pause  menus: back
#define BTN_BS     0x40   // BS (keyboard undo / back)
#define BTN_RESET  0x80   // F1 (instant retry)
#define BTN_DIRS   0x0F
#define BTN_OK     BTN_A
#define BTN_BACK   (BTN_B | BTN_BS)

extern u8 g_held;      // buttons down this frame
extern u8 g_pressed;   // buttons that went down this frame
extern u8 g_released;  // buttons that went up this frame

void ctrl_init(void);
void ctrl_update(void);          // call once per frame
u8   ctrl_dir_repeat(void);      // direction with auto-repeat (play field)
void ctrl_wait_release(void);

//=============================================================================
// sound.c
//=============================================================================

// sound.c - runs from the VBlank interrupt; these only post requests
void sound_init(void);
void sound_play(u16 period, u8 vol, u8 dur);   // effect on channel A
void music_play(u8 song);                       // SONG_xxx from music.h
void music_stop(void);
bool music_playing(void);
u8   music_current(void);                       // last SONG_xxx requested, 0xFF none
#define SFX_CURSOR()  sound_play(100, 8, 2)
#define SFX_OK()      sound_play(60, 12, 6)
#define SFX_BUMP()    sound_play(400, 8, 4)

//=============================================================================
// progress.c - cleared levels, unlocked chapters
//=============================================================================

extern u8 g_unlocked;   // number of chapters open (>= 1)

void progress_init(void);
bool progress_is_cleared(u8 level);
void progress_set_cleared(u8 level);
bool progress_is_perfect(u8 level);
void progress_set_perfect(u8 level);
u8   progress_chapter_cleared(u8 chapter);
bool progress_try_unlock(u8 chapter);   // true if chapter+1 became open now
i8   progress_find_password(const u8* pw);  // chapter index or -1

//=============================================================================
// Screens
//=============================================================================

enum {
    STATE_TITLE,
    STATE_PASSWORD,
    STATE_SELECT,
    STATE_PLAY,
    STATE_MUSIC,
    STATE_STORY,
    STATE_GALLERY,
};

extern u8 g_cur_chapter;
extern u8 g_cur_level;   // global level index

u8 title_run(void);      // menu.c - each returns the next state
u8 password_run(void);
u8 select_run(void);
u8 music_test_run(void);
extern u8 g_frame_count;   // free-running frame counter for small animations
extern bool g_cheat;       // hidden auto-solve unlocked
extern u8 g_sol_buf[];     // packed solution, 2 bits per move (0 U, 1 R, 2 D, 3 L)
u16 solution_load(u8 level);   // main.c (segment 0); returns the move count
void seg_copy(u8 seg, const u8* src, u8* dst, u16 n);   // main.c (segment 0)
void seg_to_vram(u8 seg, const u8* src, u16 vaddr, u16 n); // main.c, n = 256*k
u8 play_run(void);       // play.c

// story.c - illustrated scenes (prologue, interludes, ending)
extern u8 g_story_next;  // scene for STATE_STORY, 0xFF = none
void story_init(void);
bool story_seen(u8 scene);
void story_mark_seen(u8 last);   // scenes 0..last count as seen
void story_play(u8 scene);
u8 story_run(void);
u8 gallery_run(void);    // replay scenes already seen
