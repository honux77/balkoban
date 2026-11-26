// ____________________________
// ██▀▀█▀▀██▀▀▀▀▀▀▀█▀▀█
// ██  ▀  █▄  ▀██▄ ▀ ▄█ ▄▀▀ █
// █  █ █  ▀▀  ▄█  █  █ ▀▄█ █▄
// ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀
//  balkoban - MSX2 Sokoban project config
//─────────────────────────────────────────

// Project name (output filename)
ProjName = "balkoban";

// Source files (relative to project root)
ProjModules = [ "src/main", "src/video", "src/ctrl", "src/progress", "src/menu", "src/play", "src/levels", "src/gfx", "src/sound", "src/music", "src/story" ];

// Add src/ to include path so #include "levels.h" works from src/main.c
AddOpt = `-I${ProjDir}src`;

// Use Homebrew SDCC (bundled binary is Linux-only)
SDCCPath  = "/opt/homebrew/";
Compiler  = "/opt/homebrew/bin/sdcc";
Assembler = "/opt/homebrew/bin/sdasz80";
Linker    = "/opt/homebrew/bin/sdcc";
MakeLib   = "/opt/homebrew/bin/sdar";

// Skip MSXgl packaging (MSXhex is Linux-only); build.sh does conversion
DoPackage = false;
DoDeploy  = false;

// MSXgl library modules
LibModules = [ "system", "bios", "vdp", "input", "memory", "psg" ];

// Target: MSX2
Machine = "2";

// Output format: 64KB ASCII16 MegaROM. Segments 0-1 = main program at
// 4000h-BFFFh; extra data segments live in src/balkoban_s<N>_b1.c (bank 1 = 8000h)
Target = "ROM_ASCII16";
ROMSize = 1024;
ProjSegments = "src/balkoban";

// Don't auto-run after build (no emulator path set)
DoRun = false;
