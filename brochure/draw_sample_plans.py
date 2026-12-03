"""Redraws the two Raymond Ten X unit plans (1 BHK, 2 BHK) as SVG (the pictures the user sent never reached the machine as files). Output goes next to this file: render to PNG, trim the caption, then python brochure/add_sample_plans.py."""
from pathlib import Path
OUT = Path(__file__).parent
WALL, GREY, TILE, MARBLE, RUG, BLUE, INK = '#4a4a4c', '#8d8d8f', '#f6ebdc', '#d9c8a8', '#fbfbfb', '#2b4f9e', '#1a1a1a'

class S:
    def __init__(self, w, h): self.w, self.h, self.p = w, h, []
    def add(self, s): self.p.append(s)
    def rect(self, x, y, w, h, fill=WALL, stroke='none', sw=2, rx=0): self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" rx="{rx}"/>')
    def poly(self, pts, fill, stroke='none'): self.add(f'<polygon points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    def circ(self, cx, cy, r, fill=RUG, stroke='#666', sw=2): self.add(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')
    def ell(self, cx, cy, rx, ry, fill=RUG, stroke='#777'): self.add(f'<ellipse cx="{cx}" cy="{cy}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    def line(self, x1, y1, x2, y2, c='#555', sw=2): self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{c}" stroke-width="{sw}"/>')
    def door(self, hx, hy, r, a0, a1):
        """a door leaf from the hinge (hx,hy) with its swing arc, angles in degrees (0 = right, 90 = down)"""
        import math
        x0, y0, x1, y1 = hx + r * math.cos(math.radians(a0)), hy + r * math.sin(math.radians(a0)), hx + r * math.cos(math.radians(a1)), hy + r * math.sin(math.radians(a1))
        self.add(f'<path d="M{hx},{hy} L{x0:.1f},{y0:.1f} A{r},{r} 0 0 {1 if a1 > a0 else 0} {x1:.1f},{y1:.1f} Z" fill="rgba(255,255,255,.55)" stroke="#666" stroke-width="2"/>')
    def text(self, x, y, lines, size=23, weight=400, anchor='middle', fam='Arial, Helvetica, sans-serif', fill=INK, ls=0.5):
        for i, t in enumerate(lines if isinstance(lines, list) else [lines]):
            self.add(f'<text x="{x}" y="{y + i * (size + 3)}" font-family="{fam}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" fill="{fill}" letter-spacing="{ls}">{t}</text>')
    def window(self, x, y, w, h=7): self.rect(x, y, w, h, '#fff', BLUE, 2); self.line(x, y + h / 2, x + w, y + h / 2, BLUE, 2)
    def wc(self, x, y, w=62, h=52, up=False):
        self.rect(x, y, w, h, '#fff', '#666', 2, 8); self.ell(x + w * .55, y + h / 2, w * .3, h * .33, '#fff', '#555')
    def basin(self, x, y, w=50, h=50): self.rect(x, y, w, h, '#fff', '#666', 2, 4); self.circ(x + w / 2, y + h / 2, 9, '#fff', '#777')
    def bed(self, x, y, w, h, pillows_bottom=True, side='bottom'):
        self.rect(x, y, w, h, '#fff', '#444', 2, 6)
        self.rect(x + 6, y + 6, w - 12, h - 12, 'none', '#555', 1.5)
        if side == 'bottom':   # pillows at the bottom, folded cover at the top
            self.rect(x + 8, y + h * .43, w - 16, h * .3, '#e4e2dd', '#777', 1.5)
            for dx in (0.04, 0.52): self.rect(x + w * dx + 4, y + h - h * .24, w * .44, h * .2, '#fff', '#444', 2, 12)
        else:                  # pillows at the right
            self.rect(x + w * .62, y + 8, w * .35, h - 16, '#e4e2dd', '#777', 1.5)
            for dy in (0.05, 0.52): self.rect(x + w - w * .2, y + h * dy + 4, w * .17, h * .43, '#fff', '#444', 2, 12)
    def hatch(self, x, y, w, h, vertical=True):
        self.rect(x, y, w, h, '#fff', '#555', 2)
        if vertical:
            for k in range(int(h / 17)): self.line(x + 4, y + 8 + k * 17, x + w / 2, y + 2 + k * 17, '#666', 1.4); self.line(x + w / 2, y + 2 + k * 17, x + w - 4, y + 8 + k * 17, '#666', 1.4)
        else:
            for k in range(int(w / 17)): self.line(x + 8 + k * 17, y + 4, x + 2 + k * 17, y + h / 2, '#666', 1.4); self.line(x + 2 + k * 17, y + h / 2, x + 8 + k * 17, y + h - 4, '#666', 1.4)
    def shaft(self, x, y, w, h): self.rect(x, y, w, h, '#fff', '#555', 2); self.line(x, y, x + w, y + h, '#555', 2); self.line(x + w, y, x, y + h, '#555', 2)
    def sofa_set(self, x, y):
        """L shaped sofa on a white rug with an oval table, a round side table and a chair"""
        self.rect(x, y, 265, 258, RUG, '#bbb', 1.5)
        self.rect(x + 5, y + 14, 90, 232, '#fff', '#777', 2, 10)
        for k in range(3): self.line(x + 5, y + 14 + k * 77, x + 95, y + 14 + k * 77, '#777', 2)
        self.rect(x + 95, y + 14, 95, 62, '#fff', '#777', 2, 10); self.rect(x + 95, y + 14, 95, 62, 'none', '#aaa', 1)
        self.circ(x + 215, y + 40, 28, '#fff', '#777')
        self.ell(x + 135, y + 145, 36, 54, '#fff', '#777')
        self.add(f'<g transform="rotate(-32 {x + 205} {y + 215})"><rect x="{x + 165}" y="{y + 185}" width="80" height="62" rx="26" fill="#fff" stroke="#666" stroke-width="2"/><rect x="{x + 178}" y="{y + 198}" width="52" height="34" rx="14" fill="#f3f3f3" stroke="#999"/></g>')
    def svg(self, title):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" viewBox="0 0 {self.w} {self.h}"><rect width="100%" height="100%" fill="#fff"/>'
                + ''.join(self.p) + f'<text x="8" y="{self.h - 22}" font-family="Impact, \'Arial Narrow\', Arial, sans-serif" font-weight="900" font-size="42" fill="#111" letter-spacing="1">{title}</text></svg>')

def plan_2bhk():
    s = S(1500, 925)
    # floors
    s.rect(490, 30, 245, 256, TILE); s.rect(558, 98, 177, 188, '#f8eee1')
    s.poly([(628, 286), (752, 286), (752, 30), (1100, 30), (1100, 535), (990, 535), (990, 518), (752, 518), (752, 400), (628, 400)], MARBLE)
    s.rect(198, 288, 382, 349, TILE); s.rect(580, 410, 155, 227, TILE); s.rect(1118, 30, 347, 348, TILE); s.rect(1118, 378, 242, 150, TILE)
    s.rect(1360, 398, 18, 130, TILE)
    # living room
    s.sofa_set(757, 32); s.rect(1072, 78, 76, 168, '#f2f2f2', '#999', 2); s.rect(1130, 88, 14, 148, '#ddd', '#aaa', 1)
    s.rect(785, 395, 152, 95, '#fff', '#666', 2); [s.rect(796 + d, 360, 58, 40, '#fff', '#555', 2, 8) for d in (0, 75)]; [s.rect(796 + d, 490, 58, 36, '#fff', '#555', 2, 8) for d in (0, 75)]
    s.door(1100, 535, 110, 180, 270)
    # kitchen
    s.rect(600, 33, 88, 66, '#9d9d9d', '#555', 2); s.rect(606, 40, 36, 52, '#fff', '#555', 2, 6); s.rect(648, 40, 34, 52, '#fff', '#555', 2, 6); s.circ(624, 66, 9, '#fff', '#777'); s.circ(665, 66, 9, '#fff', '#777')
    s.rect(498, 140, 50, 56, '#fff', '#666', 2, 4); s.circ(523, 168, 11, '#fff', '#777'); s.rect(492, 208, 66, 66, '#f2f2f2', '#666', 2); s.line(492, 208, 558, 274, '#999', 1)
    s.text(645, 180, ['KITCHEN', "7'-0\" x 7'-0\""])
    # master bedroom
    s.rect(198, 288, 58, 114, '#fff', '#555', 2); s.rect(262, 322, 30, 54, '#fff', '#555', 2, 10)
    s.hatch(200, 402, 60, 232); s.bed(330, 405, 190, 230); s.rect(524, 590, 44, 44, '#fff', '#555', 2); s.circ(546, 612, 15, '#fff', '#555'); s.circ(546, 612, 6, '#888', '#555')
    s.rect(372, 290, 105, 18, '#fff', '#555', 2); s.door(625, 290, 100, 90, 180); s.door(520, 292, 0.1, 0, 0)
    s.text(427, 340, ['MASTER', 'BEDROOM', "11'-0\" x 10'-0\""], 23)
    # left toilet + shaft
    s.basin(685, 410, 50, 52); s.wc(668, 490, 64, 52); s.door(595, 410, 85, 0, 90); s.text(664, 580, ['TOILET', "4'-0\" x 6'-7\""], 21)
    s.rect(752, 534, 218, 103, '#fff', '#777', 2); s.text(805, 595, 'S.S.', 22); s.shaft(870, 538, 100, 99)
    # bedroom 1
    s.bed(1240, 68, 226, 182, side='right'); s.hatch(1222, 320, 246, 58, vertical=False); s.circ(1448, 52, 17, '#fff', '#555'); s.circ(1448, 52, 7, '#888', '#555')
    s.door(1118, 378, 92, 270, 360); s.text(1272, 262, ['BEDROOM-1', "10'-0\" x 10'-0\""])
    # right toilet
    s.basin(1128, 482, 52, 44); s.wc(1208, 464, 60, 60); s.circ(1347, 410, 8, '#bbb', '#777'); s.circ(1317, 500, 7, '#bbb', '#777'); s.line(1317, 498, 1317, 520, '#555', 2)
    s.door(1118, 398, 100, 270, 360); s.text(1226, 428, ['TOILET', "7'-0\" x 3'-8\""], 21)
    s.text(1010, 330, ['LIVING/DINING', 'ROOM', "10'-0\" x 14'-0\""])
    # walls
    s.rect(468, 10, 22, 262); s.rect(468, 8, 344, 24); s.rect(640, 4, 168, 28); s.rect(735, 30, 17, 256, GREY); s.rect(335, 268, 293, 20); s.rect(490, 274, 138, 12, GREY)
    s.rect(808, 12, 242, 14, '#bbb'); s.window(808, 14, 242); s.rect(1050, 10, 142, 22); s.window(1192, 12, 208); s.rect(1400, 8, 84, 26)
    s.rect(1465, 8, 20, 392); s.rect(1210, 378, 258, 22); s.rect(1100, 30, 18, 256); s.rect(1100, 378, 18, 170); s.rect(1100, 527, 278, 20); s.rect(1360, 398, 18, 149)
    s.rect(178, 268, 20, 390); s.rect(178, 637, 808, 20); s.rect(178, 268, 160, 20); s.window(198, 270, 137)
    s.rect(580, 395, 170, 14, GREY); s.rect(580, 395, 14, 92, GREY); s.rect(735, 395, 17, 157); s.rect(752, 518, 236, 16); s.rect(968, 518, 17, 119)
    s.window(545, 12, 95); s.window(1196, 14, 200); s.window(1368, 408, 8, 100)
    return s.svg('UNIT PLAN - 2BHK')

def plan_1bhk():
    s = S(1500, 1000)
    s.rect(704, 35, 300, 320, TILE); s.rect(786, 125, 218, 230, '#f8eee1')
    s.poly([(876, 352), (1032, 352), (1032, 35), (1478, 35), (1478, 592), (1176, 592), (1176, 575), (1038, 575), (1038, 480), (876, 480)], MARBLE)
    s.rect(412, 356, 464, 424, TILE); s.rect(222, 356, 190, 304, TILE); s.rect(853, 494, 152, 200, TILE)
    # kitchen
    s.rect(838, 38, 108, 82, '#9d9d9d', '#555', 2); s.rect(846, 46, 44, 66, '#fff', '#555', 2, 6); s.rect(896, 46, 42, 66, '#fff', '#555', 2, 6); s.circ(868, 80, 11, '#fff', '#777'); s.circ(917, 80, 11, '#fff', '#777')
    s.rect(718, 180, 62, 66, '#fff', '#666', 2, 4); s.circ(748, 213, 12, '#fff', '#777'); s.rect(710, 256, 82, 78, '#f2f2f2', '#666', 2); s.line(710, 256, 792, 334, '#999', 1)
    s.text(902, 226, ['KITCHEN', "7'-0\" x 7'-0\""])
    # living
    s.sofa_set(1040, 38)
    s.rect(1424, 122, 34, 184, '#f2f2f2', '#999', 2); s.rect(1240, 400, 150, 170, '#fff', '#666', 2); [s.rect(1236 + 0, 405 + d, 38, 62, '#fff', '#555', 2, 8) for d in (0, 85)]; [s.rect(1356 + 0, 405 + d, 38, 62, '#fff', '#555', 2, 8) for d in (0, 85)]
    s.door(1040, 448, 130, 90, 0); s.text(1125, 396, ['LIVING/DINING', 'ROOM', "10'-0\" x 12'-6\""])
    # bedroom 1
    s.rect(412, 458, 74, 98, '#fff', '#555', 2); s.rect(466, 482, 26, 52, '#fff', '#555', 2, 10); s.hatch(414, 556, 62, 222)
    s.bed(570, 515, 224, 265); s.circ(808, 752, 16, '#fff', '#555'); s.circ(808, 752, 6, '#888', '#555'); s.rect(612, 358, 112, 16, '#fff', '#555', 2)
    s.door(876, 360, 118, 90, 180); s.text(680, 474, ['BEDROOM-1', "10'-0\" x 10'-0\""])
    # toilet + shaft
    s.basin(226, 360, 52, 70); s.wc(232, 474, 72, 62); s.circ(236, 583, 8, '#aaa', '#777'); s.door(300, 358, 108, 0, 90)
    s.line(246, 622, 380, 636, '#777', 4); s.text(312, 576, ['TOILET', "4'-0\" x 6'-7\""], 21)
    s.rect(205, 660, 184, 142, '#fff', '#888', 2); s.text(305, 732, 'S.S.', 23)
    # powder room
    s.basin(858, 500, 46, 56); s.wc(862, 604, 70, 62); s.door(1004, 494, 70, 90, 180); s.text(930, 566, ['POWDER', 'ROOM', "3'-6\" x 4'-6\""], 21)
    s.shaft(860, 706, 170, 96); s.circ(990, 672, 8, '#bbb', '#777')
    # walls
    s.rect(682, 15, 22, 324); s.rect(682, 13, 352, 24); s.rect(1005, 35, 27, 320, GREY); s.rect(578, 332, 125, 24); s.rect(580, 340, 296, 14, GREY)
    s.rect(1032, 15, 450, 24); s.window(1100, 20, 245); s.rect(1458, 15, 24, 580); s.rect(1176, 573, 306, 22)
    s.rect(202, 332, 214, 24); s.window(414, 336, 165); s.rect(202, 332, 22, 330); s.rect(202, 660, 16, 142, GREY); s.rect(388, 780, 472, 22)
    s.rect(835, 480, 172, 14); s.rect(1005, 480, 26, 216); s.rect(835, 480, 18, 322); s.rect(1005, 690, 26, 112); s.rect(852, 690, 170, 14); s.window(890, 690, 100, 8)
    return s.svg('UNIT PLAN - 1BHK')

(OUT / '2bhk.svg').write_text(plan_2bhk()); (OUT / '1bhk.svg').write_text(plan_1bhk()); print('written')
