// balkoban - PSG sound driver: music (3 voices) + sound effects
//
// Everything that touches the PSG runs in the VBlank interrupt (H.TIMI hook),
// so music never stutters while the main code draws. The main code only posts
// requests (music_play, sound_play) through a few volatile variables.
//
// Channel use: A = drums/harmony (sound effects take it over while playing),
//              B = melody, C = bass.
#include "balkoban.h"
#include "psg.h"
#include "bios_hook.h"
#include "music.h"

// Voice kinds
#define K_SILENT  0
#define K_TONE    1
#define K_HAT     2
#define K_SNARE   3
#define K_KICK    4

typedef struct {
    const u8* ptr;    // next byte code, 0 = channel finished
    const u8* loop;   // loop point
    u8 wait;          // frames left in the current event
    u8 vol;           // channel volume 0-15
    u8 env;           // envelope type (@n)
    u8 age;           // frames since the current note started
    u8 note;          // note index into g_note_period
    u8 kind;          // K_xxx
} Voice;

static Voice s_voice[3];

// Requests from the main code (written last = "commit")
static volatile u8  s_song_req;     // 0xFF none, 0xFE stop, else song id
static volatile u8  s_song_active;  // non-zero while any voice is running
static u8 s_cur_song;               // last song requested (0xFF = none)
static u8 s_loaded;                 // song held in s_song_ram (0xFF = none)
static u8 s_song_ram[MUSIC_MAX_BYTES];   // song data lives in ROM segment MUSIC_SEG

static volatile u16 s_sfx_period;
static volatile u8  s_sfx_vol;
static volatile u8  s_sfx_len;
static volatile u8  s_sfx_req;
static u8 s_sfx_left, s_sfx_age, s_sfx_cur_vol;
static u16 s_sfx_cur_period;

#define NO_REQ   0xFF
#define STOP_REQ 0xFE

//=============================================================================
// SEQUENCER
//=============================================================================

static void voice_next(Voice* v) {
    u8 jumps = 0;
    while (v->ptr) {
        u8 b = *v->ptr++;
        if (b < 0x60) {                      // note + length
            v->note = b;
            v->kind = K_TONE;
            v->wait = *v->ptr++;
            v->age  = 0;
            return;
        }
        if (b <= 0x63) {                     // rest / drums + length
            v->kind = (b == 0x60) ? K_SILENT : (u8)(b - 0x61 + K_HAT);
            v->wait = *v->ptr++;
            v->age  = 0;
            return;
        }
        if ((b & 0xF0) == 0x70) { v->vol = b & 0x0F; continue; }
        if ((b & 0xF0) == 0x80) { v->env = b & 0x0F; continue; }
        if (b == 0xFD) { v->loop = v->ptr; continue; }
        if (b == 0xFE) {                     // jump to loop point
            if (++jumps > 2) break;          // empty loop: stop this voice
            v->ptr = v->loop;
            continue;
        }
        break;                               // 0xFF end
    }
    v->ptr  = 0;
    v->kind = K_SILENT;
    v->wait = 0;
}

static void song_start(u8 id) {
    u8 i;
    for (i = 0; i < 3; i++) {
        Voice* v = &s_voice[i];
        v->ptr  = s_song_ram + g_song_chan[id][i];
        v->loop = v->ptr;
        v->vol  = 12;
        v->env  = 0;
        v->kind = K_SILENT;
        v->wait = 0;
        v->age  = 0;
    }
}

static void song_stop(void) {
    u8 i;
    for (i = 0; i < 3; i++) {
        s_voice[i].ptr  = 0;
        s_voice[i].kind = K_SILENT;
        s_voice[i].wait = 0;
    }
}

// Volume after the envelope, for a tone
static u8 tone_volume(const Voice* v) {
    u8 vol = v->vol, age = v->age, d;
    switch (v->env) {
    case 1:                                  // pluck: fast decay to a quarter
        d = age >> 1;
        return (d >= vol - (vol >> 2)) ? (vol >> 2) : vol - d;
    case 2:                                  // soft: slow decay to a half
        d = age >> 3;
        return (d >= (vol >> 1)) ? (vol >> 1) : vol - d;
    case 3:                                  // accent: loud attack, then -3
        return (age < 3 || vol < 3) ? vol : vol - 3;
    default:
        return vol;
    }
}

//=============================================================================
// INTERRUPT HANDLER
//=============================================================================

static void sound_isr(void) {
    u8 i, mix = 0, noise = 0xFF;
    u8 req = s_song_req;
    bool any = false;

    if (req != NO_REQ) {
        s_song_req = NO_REQ;
        if (req == STOP_REQ) song_stop(); else song_start(req);
    }
    if (s_sfx_req) {
        s_sfx_req = 0;
        s_sfx_cur_period = s_sfx_period;
        s_sfx_cur_vol = s_sfx_vol;
        s_sfx_left = s_sfx_len;
        s_sfx_age = 0;
    }

    for (i = 0; i < 3; i++) {
        Voice* v = &s_voice[i];
        u8 vol = 0;
        u16 period = 0;

        if (v->ptr || v->wait) {
            any = true;
            if (v->wait) { v->wait--; v->age++; }
            if (!v->wait && v->ptr) voice_next(v);
        }

        switch (v->kind) {
        case K_TONE:
            period = g_note_period[v->note];
            vol = tone_volume(v);
            mix |= (u8)(1 << i);
            break;
        case K_HAT:
            noise = 1;
            vol = (v->age < 3) ? (u8)(9 - v->age * 3) : 0;
            mix |= (u8)(8 << i);
            break;
        case K_SNARE:
            noise = 14;
            vol = (v->age < 6) ? (u8)(12 - v->age * 2) : 0;
            mix |= (u8)(8 << i);
            break;
        case K_KICK:
            period = 900 + (u16)v->age * 500;
            vol = (v->age < 5) ? (u8)(14 - v->age * 3) : 0;
            mix |= (u8)(1 << i);
            break;
        }

        if (i == 0 && s_sfx_left) {          // sound effect owns channel A
            s_sfx_left--;
            s_sfx_age++;
            period = s_sfx_cur_period;
            vol = s_sfx_cur_vol;
            if ((s_sfx_age & 1) == 0 && s_sfx_cur_vol > 4) s_sfx_cur_vol--;
            mix = (u8)((mix & ~0x09) | 0x01);   // tone A on, noise A off
        }

        PSG_SetTone(i, period);
        PSG_SetVolume(i, vol);
    }
    if (noise != 0xFF) PSG_SetNoise(noise);
    PSG_SetMixer(mix);
    PSG_Apply();
    s_song_active = any;
}

//=============================================================================
// API (main code)
//=============================================================================

void sound_init(void) {
    u8 i;
    s_song_req = NO_REQ;
    s_song_active = 0;
    s_cur_song = 0xFF;
    s_loaded = 0xFF;
    s_sfx_req = 0;
    s_sfx_left = 0;
    for (i = 0; i < 3; i++) {
        s_voice[i].ptr = 0;
        s_voice[i].kind = K_SILENT;
        s_voice[i].wait = 0;
        PSG_SetVolume(i, 0);
    }
    PSG_SetMixer(0);
    PSG_Apply();
    DisableInterrupt();
    BIOS_SetHookDirectCallback(H_TIMI, sound_isr);
    EnableInterrupt();
}

void sound_play(u16 period, u8 vol, u8 dur) {
    s_sfx_period = period;
    s_sfx_vol = vol;
    s_sfx_len = dur;
    s_sfx_req = 1;                           // commit last
}

void music_play(u8 song) {
    if (s_loaded != song) {
        // stop the voices before their data is overwritten, then copy
        DisableInterrupt();
        song_stop();
        s_song_req = NO_REQ;
        s_loaded = 0xFF;
        EnableInterrupt();
        seg_copy(MUSIC_SEG, g_music_data + g_song_offset[song], s_song_ram, g_song_size[song]);
        s_loaded = song;
    }
    s_cur_song = song;
    s_song_active = 1;                       // busy until the ISR has started it
    s_song_req = song;
}

void music_stop(void) {
    s_cur_song = 0xFF;
    s_song_req = STOP_REQ;
}

u8 music_current(void) {
    return s_cur_song;
}

bool music_playing(void) {
    return s_song_req != NO_REQ || s_song_active;
}
