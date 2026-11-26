// balkoban - MSX2 Sokoban by Honux
// MSXgl / SCREEN 4 (GRAPHIC3) / ROM_32K
//
// Modules: video.c (VDP, text, tiles, sprite), ctrl.c (input),
//          progress.c (clears/unlocks), menu.c (title/password/select),
//          play.c (game), levels.c + gfx.c (generated data)

#include "balkoban.h"
#include "solutions.h"

u8 g_cur_chapter;
u8 g_cur_level;
u8 g_frame_count;
bool g_cheat;                    // auto-solve unlocked (hidden code in the pause menu)
u8 g_sol_buf[SOL_MAX_BYTES];

// Copy one level's packed solution from ROM segment SOL_SEG into g_sol_buf.
// MUST stay in segment 0 (4000h-7FFFh): it swaps bank 1 (8000h-BFFFh), where
// the rest of the program, the music and the sound ISR may live, so it runs
// with interrupts off and calls nothing while the bank is switched.
// main.c is linked first, which keeps this function low in the ROM.
u16 solution_load(u8 level) {
    u16 n, i, bytes;
    const u8* src;
    DisableInterrupt();
    SET_BANK_SEGMENT(1, SOL_SEG);
    n = g_sol_moves[level];
    src = g_sol_data + g_sol_offset[level];
    bytes = (n + 3) >> 2;
    for (i = 0; i < bytes; i++)
        g_sol_buf[i] = src[i];
    SET_BANK_SEGMENT(1, 1);
    EnableInterrupt();
    return n;
}

// Copy n bytes from ROM segment seg (seen at 8000h-BFFFh) to RAM.
// Same rules as solution_load: segment 0 only, interrupts off.
void seg_copy(u8 seg, const u8* src, u8* dst, u16 n) {
    DisableInterrupt();
    SET_BANK_SEGMENT(1, seg);
    while (n--) *dst++ = *src++;
    SET_BANK_SEGMENT(1, 1);
    EnableInterrupt();
}

void main(void) {
    u8 state = STATE_TITLE;
    g_frame_count = 0;   // RAM is not cleared at boot
    g_cheat = false;

    video_init();
    ctrl_init();
    sound_init();
    progress_init();
    story_init();

    while (1) {
        switch (state) {
        case STATE_TITLE:    state = title_run();    break;
        case STATE_PASSWORD: state = password_run(); break;
        case STATE_SELECT:   state = select_run();   break;
        case STATE_PLAY:     state = play_run();     break;
        case STATE_MUSIC:    state = music_test_run(); break;
        case STATE_STORY:    state = story_run();    break;
        case STATE_GALLERY:  state = gallery_run();  break;
        default:             state = STATE_TITLE;    break;
        }
    }
}
