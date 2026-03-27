#!/usr/bin/env python3
"""
balkoban map editor — manual tile assignment

Usage:  ./tools/.venv/bin/python3 tools/mapedit.py

Keys:
  LClick map        select cell
  RClick map        assign selected tile (or erase in erase mode)
  MClick map        erase tile
  H / V             flip horizontal / vertical
  E                 toggle erase mode
  R / Del           erase selected cell tile
  G                 toggle grid overlay
  Ctrl+Z            undo last change
  PgUp / PgDn       prev / next level
  S                 save tile_rules.json
  Q                 quit
"""
import os, sys, json, glob, copy
import pygame
from PIL import Image

# ── paths ──────────────────────────────────────────────────────────────────
SCRIPT_DIR   = os.path.dirname(os.path.abspath(__file__))
ROOT         = os.path.dirname(SCRIPT_DIR)
TILESET_PATH = os.path.join(ROOT, 'tiles', 'Sokoban - Free TIleset', 'tileset.png')
MAPS_DIR     = os.path.join(ROOT, 'maps')
CONFIG_PATH  = os.path.join(SCRIPT_DIR, 'tile_rules.json')

# ── cell types ──────────────────────────────────────────────────────────────
EMPTY=0; WALL=1; BOX=2; GOAL=3; BOX_GOAL=4; FLOOR=5; PLAYER=6
CHAR_MAP={' ':EMPTY,'#':WALL,'$':BOX,'.':GOAL,'*':BOX_GOAL,'@':PLAYER,'+':PLAYER}
CELL_NAMES={0:'EMPTY',1:'WALL',2:'BOX',3:'GOAL',4:'BOX_GOAL',5:'FLOOR',6:'PLAYER'}

# ── display ─────────────────────────────────────────────────────────────────
TILE_SZ  = 16
MAP_ZOOM = 3
TS_ZOOM  = 4
TS_COLS  = TS_ROWS = 5

SIDEBAR_X = 640
WIN_W, WIN_H = 1000, 700

C_BG      = (24, 24, 32)
C_GRID    = (55, 55, 75)
C_SEL_MAP = (255, 220,  0)
C_SEL_TS  = (  0, 220, 255)
C_TEXT    = (190, 190, 190)
C_TITLE   = (255, 255, 180)
C_EMPTY   = ( 10,  10,  14)
C_PLAYER  = ( 80, 220,  80)
C_ERASE   = (220,  50,  50)   # red = erase mode

# ── helpers ─────────────────────────────────────────────────────────────────

def load_tileset():
    pil = Image.open(TILESET_PATH).convert('RGBA')
    tiles = [[None]*TS_COLS for _ in range(TS_ROWS)]
    for r in range(TS_ROWS):
        for c in range(TS_COLS):
            crop = pil.crop((c*TILE_SZ, r*TILE_SZ, (c+1)*TILE_SZ, (r+1)*TILE_SZ))
            tiles[r][c] = pygame.image.fromstring(crop.tobytes(), crop.size, 'RGBA')
    return tiles

def parse_map_files():
    result = []
    for path in sorted(glob.glob(os.path.join(MAPS_DIR, '*.txt'))):
        fname = os.path.basename(path)
        name, buf = None, []
        with open(path, encoding='utf-8', errors='ignore') as f:
            for raw in f:
                line = raw.rstrip('\n')
                is_map = bool(line) and all(ch in '#@+$*. \t' for ch in line) and '#' in line
                if is_map: buf.append(line)
                else:
                    if buf: result.append((fname, name or f'Level {len(result)+1}', buf)); buf = []
                    s = line.strip()
                    name = s if s and not s.startswith(';') and not s.startswith(':') else None
        if buf: result.append((fname, name or f'Level {len(result)+1}', buf))
    return result

def text_to_grid(lines):
    h, w = len(lines), max(len(l) for l in lines) if lines else 0
    g = [[EMPTY]*w for _ in range(h)]
    for r, line in enumerate(lines):
        for c, ch in enumerate(line): g[r][c] = CHAR_MAP.get(ch, EMPTY)
    return g, w, h

def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH) as f: return json.load(f)
    return {'overrides': {}}

def save_config(cfg):
    with open(CONFIG_PATH, 'w') as f: json.dump(cfg, f, indent=2)
    print(f'Saved → {CONFIG_PATH}')

# ── editor ───────────────────────────────────────────────────────────────────

class Editor:

    def __init__(self):
        pygame.init()
        self.screen = pygame.display.set_mode((WIN_W, WIN_H))
        pygame.display.set_caption('balkoban tile map editor')
        self.clock  = pygame.time.Clock()
        self.font   = pygame.font.SysFont('monospace', 11)
        self.font_b = pygame.font.SysFont('monospace', 13, bold=True)

        self.tiles  = load_tileset()
        self.levels = parse_map_files()
        self.cfg    = load_config()
        if 'overrides' not in self.cfg: self.cfg['overrides'] = {}

        if not self.levels:
            print('No levels found in', MAPS_DIR); sys.exit(1)

        self.sel_ts    = (0, 0)
        self.flip_h    = False
        self.flip_v    = False
        self.show_grid = True
        self.erase_mode= False
        self.status    = ''
        self._tile_cache   = {}
        self._undo_stack   = []

        self.sel_cell  = None
        self.map_ox = self.map_oy = 0
        self.ts_x = self.ts_y = 0

        self.load_level(0)

    # ── level ───────────────────────────────────────────────────────────────

    def load_level(self, idx):
        self.level_idx = idx % len(self.levels)
        fname, lname, lines = self.levels[self.level_idx]
        self.fname = fname
        self.lname = lname
        self.grid, self.map_w, self.map_h = text_to_grid(lines)
        self.sel_cell    = None
        self._undo_stack.clear()

    # ── tile logic ───────────────────────────────────────────────────────────

    def _lvl_key(self): return str(self.level_idx)

    def get_tile(self, r, c):
        """Return tile tuple (ts_r, ts_c, fh, fv) or None if unassigned."""
        v = self.cfg['overrides'].get(self.fname, {}).get(self._lvl_key(), {}).get(f'{r},{c}')
        return tuple(v) if v is not None else None

    def has_tile(self, r, c):
        return self.get_tile(r, c) is not None

    def set_tile(self, r, c, ts_r, ts_c, fh, fv):
        (self.cfg['overrides']
             .setdefault(self.fname, {})
             .setdefault(self._lvl_key(), {})[f'{r},{c}']) = [ts_r, ts_c, fh, fv]

    def erase_tile(self, r, c):
        try: del self.cfg['overrides'][self.fname][self._lvl_key()][f'{r},{c}']
        except KeyError: pass

    # ── undo ────────────────────────────────────────────────────────────────

    def _push_undo(self):
        snapshot = copy.deepcopy(
            self.cfg['overrides'].get(self.fname, {}).get(self._lvl_key(), {}))
        self._undo_stack.append((self.fname, self._lvl_key(), snapshot))
        if len(self._undo_stack) > 50: self._undo_stack.pop(0)

    def undo(self):
        if not self._undo_stack:
            self.status = 'Nothing to undo'; return
        fname, lvl_key, snapshot = self._undo_stack.pop()
        self.cfg['overrides'].setdefault(fname, {})[lvl_key] = snapshot
        self.status = f'Undo  ({len(self._undo_stack)} left)'

    # ── rendering ────────────────────────────────────────────────────────────

    def scaled_tile(self, ts_r, ts_c, zoom, fh=False, fv=False):
        key = (ts_r, ts_c, zoom, fh, fv)
        if key not in self._tile_cache:
            s = pygame.transform.scale(self.tiles[ts_r][ts_c], (TILE_SZ*zoom, TILE_SZ*zoom))
            if fh: s = pygame.transform.flip(s, True,  False)
            if fv: s = pygame.transform.flip(s, False, True)
            self._tile_cache[key] = s
        return self._tile_cache[key]

    def draw_map(self):
        cell_px = TILE_SZ * MAP_ZOOM
        ox = max(4, (SIDEBAR_X - self.map_w * cell_px) // 2)
        oy = max(4, (WIN_H - 40 - self.map_h * cell_px) // 2)
        self.map_ox, self.map_oy = ox, oy

        for r in range(self.map_h):
            for c in range(self.map_w):
                px = ox + c * cell_px
                py = oy + r * cell_px
                info = self.get_tile(r, c)
                if info is None:
                    pygame.draw.rect(self.screen, C_EMPTY, (px, py, cell_px, cell_px))
                else:
                    self.screen.blit(self.scaled_tile(*info[:2], MAP_ZOOM, *info[2:]), (px, py))

                if self.grid[r][c] == PLAYER:
                    pygame.draw.circle(self.screen, C_PLAYER,
                                       (px + cell_px//2, py + cell_px//2), cell_px//4)

                if self.show_grid:
                    pygame.draw.rect(self.screen, C_GRID, (px, py, cell_px, cell_px), 1)

        if self.sel_cell:
            sr, sc = self.sel_cell
            px = ox + sc * cell_px; py = oy + sr * cell_px
            color = C_ERASE if self.erase_mode else C_SEL_MAP
            pygame.draw.rect(self.screen, color, (px, py, cell_px, cell_px), 3)

    def draw_sidebar(self):
        sx = SIDEBAR_X + 10
        y  = 10

        # erase mode banner
        if self.erase_mode:
            pygame.draw.rect(self.screen, C_ERASE, (sx, y, 340, 20), 0)
            self.screen.blit(self.font_b.render('ERASE MODE  [E] to exit', True, (255,255,255)),
                             (sx+4, y+3)); y += 24
        else:
            y += 4

        # tileset picker
        self.screen.blit(self.font_b.render('TILESET', True, C_TITLE), (sx, y)); y += 16
        cell = TILE_SZ * TS_ZOOM + 2
        self.ts_x, self.ts_y = sx, y
        for r in range(TS_ROWS):
            for c in range(TS_COLS):
                px = sx + c * cell; py = y + r * cell
                self.screen.blit(self.scaled_tile(r, c, TS_ZOOM), (px, py))
                border = C_SEL_TS if (r,c) == self.sel_ts else C_GRID
                pygame.draw.rect(self.screen, border, (px, py, TILE_SZ*TS_ZOOM, TILE_SZ*TS_ZOOM), 2)
        y += TS_ROWS * cell + 10

        # flip state
        self.screen.blit(self.font.render(
            f'[H] FlipH:{self.flip_h}  [V] FlipV:{self.flip_v}',
            True, C_TEXT), (sx, y)); y += 18

        # selected cell info
        if self.sel_cell:
            sr, sc = self.sel_cell
            ct   = self.grid[sr][sc]
            info = self.get_tile(sr, sc)
            tag  = '(assigned)' if info else '(empty)'
            self.screen.blit(self.font_b.render(
                f'({sr},{sc}) {CELL_NAMES[ct]}  {tag}', True, C_TITLE), (sx, y)); y += 15
            if info:
                tr, tc, fh, fv = info
                self.screen.blit(self.font.render(
                    f'tile({tr},{tc}) fH:{fh} fV:{fv}', True, C_TEXT), (sx, y)); y += 12
                self.screen.blit(self.scaled_tile(tr, tc, TS_ZOOM, fh, fv), (sx, y))
                y += TILE_SZ*TS_ZOOM + 6
        y += 6

        # controls
        for txt, bold in [
            ('Controls',              True),
            ('LClick   select cell',  False),
            ('RClick   assign tile',  False),
            ('MClick   erase tile',   False),
            ('[E]      erase mode',   False),
            ('[R/Del]  erase cell',   False),
            ('[H/V]    flip',         False),
            ('[G]      grid on/off',  False),
            ('[Ctrl+Z] undo',         False),
            ('[PgUp/Dn] level',       False),
            ('[S] save  [Q] quit',    False),
        ]:
            f = self.font_b if bold else self.font
            c = C_TITLE    if bold else C_TEXT
            self.screen.blit(f.render(txt, True, c), (sx, y)); y += 14

        if self.status:
            self.screen.blit(self.font_b.render(self.status, True, (100,255,100)),
                             (sx, WIN_H - 52))

    def draw_statusbar(self):
        y = WIN_H - 36
        pygame.draw.rect(self.screen, (18,18,26), (0, y, WIN_W, 36))
        fname, lname, _ = self.levels[self.level_idx]
        txt = f'  {self.level_idx+1}/{len(self.levels)}  [{fname}]  {lname}  ({self.map_w}×{self.map_h})'
        self.screen.blit(self.font.render(txt, True, C_TEXT), (0, y+12))

    # ── input ────────────────────────────────────────────────────────────────

    def on_map_click(self, mx, my, button):
        cell_px = TILE_SZ * MAP_ZOOM
        c = (mx - self.map_ox) // cell_px
        r = (my - self.map_oy) // cell_px
        if not (0 <= r < self.map_h and 0 <= c < self.map_w):
            return
        self.sel_cell = (r, c)

        if button == 2:  # middle click → erase
            self._push_undo()
            self.erase_tile(r, c)
            self.status = f'Erased ({r},{c})'
        elif button == 3:  # right click
            if self.erase_mode:
                self._push_undo()
                self.erase_tile(r, c)
                self.status = f'Erased ({r},{c})'
            else:
                ts_r, ts_c = self.sel_ts
                self._push_undo()
                self.set_tile(r, c, ts_r, ts_c, self.flip_h, self.flip_v)
                self.status = f'Set ({r},{c}) → tile({ts_r},{ts_c})'

    def on_ts_click(self, mx, my):
        cell = TILE_SZ * TS_ZOOM + 2
        c = (mx - self.ts_x) // cell
        r = (my - self.ts_y) // cell
        if 0 <= r < TS_ROWS and 0 <= c < TS_COLS:
            self.sel_ts = (r, c)
            self.erase_mode = False
            if self.sel_cell:
                sr, sc = self.sel_cell
                self._push_undo()
                self.set_tile(sr, sc, r, c, self.flip_h, self.flip_v)
                self.status = f'Set {self.sel_cell} → tile({r},{c})'

    # ── main loop ─────────────────────────────────────────────────────────────

    def run(self):
        running = True
        while running:
            self.screen.fill((12, 12, 18))

            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    running = False

                elif ev.type == pygame.KEYDOWN:
                    k = ev.key
                    if   k == pygame.K_q:    running = False
                    elif k == pygame.K_s:    save_config(self.cfg); self.status = 'Saved!'
                    elif k == pygame.K_g:    self.show_grid = not self.show_grid
                    elif k == pygame.K_h:    self.flip_h = not self.flip_h
                    elif k == pygame.K_v:    self.flip_v = not self.flip_v
                    elif k == pygame.K_e:
                        self.erase_mode = not self.erase_mode
                        self.status = 'Erase ON' if self.erase_mode else 'Erase OFF'
                    elif k in (pygame.K_r, pygame.K_DELETE, pygame.K_BACKSPACE):
                        if self.sel_cell:
                            self._push_undo()
                            self.erase_tile(*self.sel_cell)
                            self.status = f'Erased {self.sel_cell}'
                    elif k == pygame.K_z and (ev.mod & pygame.KMOD_CTRL):
                        self.undo()
                    elif k == pygame.K_PAGEDOWN:
                        self.load_level(self.level_idx + 1); self.status = ''
                    elif k == pygame.K_PAGEUP:
                        self.load_level(self.level_idx - 1); self.status = ''

                elif ev.type == pygame.MOUSEBUTTONDOWN:
                    mx, my = ev.pos
                    if mx < SIDEBAR_X:
                        if ev.button in (1, 2, 3):
                            self.on_map_click(mx, my, ev.button)
                    else:
                        ts_bottom = self.ts_y + TS_ROWS * (TILE_SZ*TS_ZOOM + 2)
                        if self.ts_y <= my < ts_bottom and ev.button == 1:
                            self.on_ts_click(mx, my)

            self.draw_map()
            self.draw_sidebar()
            self.draw_statusbar()
            pygame.display.flip()
            self.clock.tick(60)

        pygame.quit()


if __name__ == '__main__':
    Editor().run()
