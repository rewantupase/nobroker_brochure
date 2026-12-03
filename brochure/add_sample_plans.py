#!/usr/bin/env python3
"""Puts the two unit plans (1 BHK, 2 BHK) into the website's Raymond Ten X sample.

    python brochure/add_sample_plans.py 1bhk.png 2bhk.png [--sample web/sample]

- copies the pictures to <sample>/images/1bhk_layout.png and 2bhk_layout.png (long side up to 1600 px, so they stay sharp)
- points the sample workbook's floor_plans sheet at them (plan_image) and writes the room sizes into `rooms`
  (name|size;name|size ...), read from the plans: kitchen, bedrooms, living/dining, toilets
The sample workbook lives base64-encoded in <sample>/raymond.xlsx.txt.
"""
import argparse, base64, io, sys
from pathlib import Path
from PIL import Image
import openpyxl

ROOT = Path(__file__).resolve().parent.parent
ROOMS = {
    "1 BHK": "Living / dining|10'-0\" x 12'-6\";Kitchen|7'-0\" x 7'-0\";Bedroom 1|10'-0\" x 10'-0\";Toilet|4'-0\" x 6'-7\";Powder room|3'-6\" x 4'-6\"",
    "2 BHK": "Living / dining|10'-0\" x 14'-0\";Kitchen|7'-0\" x 7'-0\";Master bedroom|11'-0\" x 10'-0\";Bedroom 1|10'-0\" x 10'-0\";Toilet 1|4'-0\" x 6'-7\";Toilet 2|7'-0\" x 3'-8\"",
}

def main():
    ap = argparse.ArgumentParser(); ap.add_argument("plan_1bhk"); ap.add_argument("plan_2bhk"); ap.add_argument("--sample", default=str(ROOT / "web" / "sample"))
    a = ap.parse_args(); sample = Path(a.sample); img_dir = sample / "images"; img_dir.mkdir(parents=True, exist_ok=True)
    for src, name in ((a.plan_1bhk, "1bhk_layout.png"), (a.plan_2bhk, "2bhk_layout.png")):
        im = Image.open(src).convert("RGB"); im.thumbnail((1600, 1600), Image.LANCZOS); im.save(img_dir / name, optimize=True)
        print(f"{name}: {im.size[0]}x{im.size[1]}")
    txt = sample / "raymond.xlsx.txt"
    wb = openpyxl.load_workbook(io.BytesIO(base64.b64decode(txt.read_text())))
    ws = wb["floor_plans"]; head = [c.value for c in ws[1]]
    for r in range(2, ws.max_row + 1):
        t = ws.cell(r, head.index("floor_plan_type") + 1).value
        if t in ROOMS:
            ws.cell(r, head.index("plan_image") + 1, f"images/{str(t).split()[0]}bhk_layout.png"); ws.cell(r, head.index("rooms") + 1, ROOMS[t])
    buf = io.BytesIO(); wb.save(buf); txt.write_text(base64.b64encode(buf.getvalue()).decode())
    print("sample workbook updated:", [[c.value for c in row] for row in ws.iter_rows(min_row=2)])

if __name__ == "__main__":
    sys.exit(main())
