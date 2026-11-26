// balkoban - MSX2 Sokoban by Honux
// MSXgl / SCREEN 4 (GRAPHIC3) / ROM_32K
//
// Modules: video.c (VDP, text, tiles, sprite), ctrl.c (input),
//          progress.c (clears/unlocks), menu.c (title/password/select),
//          play.c (game), levels.c + gfx.c (generated data)

#include "balkoban.h"

u8 g_cur_chapter;
u8 g_cur_level;
u8 g_frame_count;

void main(void) {
    u8 state = STATE_TITLE;
    g_frame_count = 0;   // RAM is not cleared at boot

    video_init();
    ctrl_init();
    sound_init();
    progress_init();

    while (1) {
        switch (state) {
        case STATE_TITLE:    state = title_run();    break;
        case STATE_PASSWORD: state = password_run(); break;
        case STATE_SELECT:   state = select_run();   break;
        case STATE_PLAY:     state = play_run();     break;
        case STATE_MUSIC:    state = music_test_run(); break;
        default:             state = STATE_TITLE;    break;
        }
    }
}
