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
ProjModules = [ "src/main", "src/video", "src/ctrl", "src/progress", "src/menu", "src/play", "src/levels", "src/gfx", "src/sound", "src/music" ];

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

// Output format: 32KB ROM cartridge (page 1+2: 0x4000-0xBFFF)
Target = "ROM_32K";

// Don't auto-run after build (no emulator path set)
DoRun = false;
