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
bool g_cheat;                    // auto-solve unlocked (hidden code on the title screen)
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

// Send n bytes (n = 256 * k, k >= 1) from HL to the VDP data port.
// sdcccall(1): src in HL, n in DE.
static void vram_otir(const u8* src, u16 n) __naked {
    src; n;
    __asm
        ld   c, #0x98
        ld   b, #0
    00001$:
        otir
        dec  d
        jr   nz, 00001$
        ret
    __endasm;
}

// Copy n bytes (a multiple of 256, at most 16 KB) from ROM segment seg
// (seen at 8000h-BFFFh) to VRAM address vaddr (< 64 KB, 17-bit mode).
// Same rules as seg_copy. Works in 2 KB pieces so interrupts are never
// off for more than ~12 ms. Turn the display off first in bitmap modes:
// otir is faster than the V9938 accepts while it draws.
void seg_to_vram(u8 seg, const u8* src, u16 vaddr, u16 n) {
    while (n) {
        u16 k = n > 2048 ? 2048 : n;
        DisableInterrupt();
        io_VDP_Reg = (u8)(vaddr >> 14);         // R#14: A16-A14
        io_VDP_Reg = 0x80 | 14;
        io_VDP_Reg = (u8)vaddr;                 // A7-A0
        io_VDP_Reg = (u8)((vaddr >> 8) & 0x3F) | 0x40;   // A13-A8, write
        SET_BANK_SEGMENT(1, seg);
        vram_otir(src, k);
        SET_BANK_SEGMENT(1, 1);
        EnableInterrupt();
        src += k; vaddr += k; n -= k;
    }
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
