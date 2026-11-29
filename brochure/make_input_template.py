#!/usr/bin/env python3
"""Writes the blank input workbook the resale team fills for each society:
   input_template/NoBroker_brochure_input.xlsx"""
from pathlib import Path
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation

OUT = Path(__file__).resolve().parent.parent / "input_template" / "NoBroker_brochure_input.xlsx"
RED = PatternFill("solid", fgColor="FD3752"); PINK = PatternFill("solid", fgColor="FFE9EC"); GREY = PatternFill("solid", fgColor="F2F2F2")
H = Font(bold=True, color="FFFFFF"); B = Font(bold=True)

def sheet(wb, name, headers, widths, rows=(), notes=None):
    ws = wb.create_sheet(name); ws.append(headers)
    for i, h in enumerate(headers, 1):
        c = ws.cell(1, i); c.font = H; c.fill = RED; c.alignment = Alignment(vertical="center")
        ws.column_dimensions[c.column_letter].width = widths[i - 1]
    for r in rows: ws.append(list(r))
    ws.freeze_panes = "A2"
    if notes: ws.cell(1, len(headers) + 2, notes).font = Font(italic=True, color="8C8F8F")
    return ws

def main():
    wb = openpyxl.Workbook(); rd = wb.active; rd.title = "README"
    rd.column_dimensions["A"].width = 120
    for line in [
        ("NoBroker resale brochure: input workbook", True),
        ("Fill one copy of this file per society. Only the 'society' and 'units' sheets are required; leave any other sheet empty to skip it.", False),
        ("", False),
        ("1. society: name, locality, tagline, about text and other one-off facts (column B).", False),
        ("2. units: one row per home you have listed. Rows with status other than 'available' are ignored. Price is in LAKH (1.25 Cr = 125).", False),
        ("3. floor_plans: one row per layout type used in the units sheet (e.g. '2 BHK' or '2 BHK Type A'): carpet / builtup area and vastu notes.", False),
        ("4. amenities: name + category (first category = row 1 on the amenities page, second = row 2). The first 8 also get icons on the BHK page.", False),
        ("5. location: commute times shown under Connectivity (e.g. Metro | Majiwada Junction | 2 min).", False),
        ("6. highlights: up to 7 big numbers for the society page (e.g. 14 | acres of planned development).", False),
        ("7. nearby: up to 4 similar societies with the number of homes and starting price (in lakh) per BHK.", False),
        ("8. images: every picture in the brochure. Paste a public link (Google Drive 'Anyone with the link', Dropbox, any https image URL)", False),
        ("   or a file name relative to this workbook. Leave blank and upload it later in the brochure app, or drop a file named <slot>.jpg in an", False),
        ("   'images' folder next to this workbook (e.g. images/2bhk_layout.png). Uploads in the app win over links.", False),
        ("", False),
        ("Image slot names for layouts use the floor_plan_type without spaces: '2 BHK' -> 2bhk_layout, 2bhk_photo_1 ... 2bhk_photo_3.", False),
    ]:
        rd.append([line[0]]); rd.cell(rd.max_row, 1).font = Font(bold=line[1], size=14 if line[1] else 11)

    ws = sheet(wb, "society", ["key", "value", "what to enter"], [22, 60, 70], [
        ("name", "", "Society name, e.g. Raymond Ten X Habitat"),
        ("locality", "", "e.g. Thane West"),
        ("city", "", "e.g. Mumbai"),
        ("developer", "", "Builder name (optional)"),
        ("tagline", "", "Short line on the society photo, e.g. A township that breathes."),
        ("about_society", "", "2-4 sentences about the society"),
        ("address", "", "Full address (optional)"),
        ("floors", "", "Building height for Key Highlights, e.g. G+41 (optional; else the floors of listed homes)"),
        ("amenities_count", "", "e.g. 50+ (optional)"),
        ("qr_url", "", "Link the QR codes open, e.g. the society's NoBroker page (optional; default nobroker.in)"),
    ])
    for r in range(2, ws.max_row + 1): ws.cell(r, 1).font = B; ws.cell(r, 2).fill = PINK
    sheet(wb, "units", ["unit_id", "tower", "floor", "bhk", "floor_plan_type", "area_sqft", "facing", "parking", "price_lac", "status"],
          [12, 10, 8, 6, 18, 10, 10, 12, 10, 12], notes="price_lac: 1.25 Cr = 125 | status: available / sold")
    v = DataValidation(type="list", formula1='"available,sold,on hold"', allow_blank=True); wb["units"].add_data_validation(v); v.add("J2:J2000")
    sheet(wb, "floor_plans", ["floor_plan_type", "bhk", "carpet_sqft", "builtup_sqft", "vastu"], [18, 6, 12, 12, 70])
    sheet(wb, "amenities", ["name", "category"], [32, 18], notes="category examples: Sports, Wellness, Community")
    sheet(wb, "location", ["category", "name", "time"], [14, 44, 10], notes="category: Metro, Malls, Schools, Hospitals, Highways")
    sheet(wb, "highlights", ["value", "label"], [12, 44], notes="max 7")
    sheet(wb, "nearby", ["name", "locality", "count_2bhk", "from_2bhk_lac", "count_3bhk", "from_3bhk_lac", "count_4bhk", "from_4bhk_lac", "show_bhk"],
          [28, 18, 11, 13, 11, 13, 11, 13, 12], notes="max 4; prices in lakh; show_bhk e.g. 2,3,4 (default 2,3; max 3; add from_1bhk_lac / from_5bhk_lac columns for other sizes)")

    slots = [("cover", "Cover photo (shown red-tinted)", "Cover"), ("society", "Society photo", "The society"),
             ("masterplan", "Masterplan or map with connectivity", "Masterplan & connectivity"),
             ("amenity_1", "Amenity photo 1 (square)", "Lifestyle & amenities"), ("amenity_2", "Amenity photo 2 (round)", "Lifestyle & amenities"),
             ("amenity_3", "Amenity photo 3", "Lifestyle & amenities"), ("connectivity", "Neighbourhood / connectivity photo", "Lifestyle & amenities")]
    for b in (1, 2, 3, 4):
        slots.append((f"{b}bhk_layout", f"{b} BHK floor plan", f"{b} BHK layout"))
        for i in (1, 2, 3): slots.append((f"{b}bhk_photo_{i}", f"{b} BHK home photo {i}", f"{b} BHK details"))
    for i in (1, 2, 3, 4): slots.append((f"nearby_{i}", f"Similar society {i} photo", "Similar societies"))
    slots.append(("thankyou", "Thank-you photo (shown red-tinted)", "Thank you"))
    ws = sheet(wb, "images", ["slot", "what to put", "page", "link_or_file"], [16, 40, 26, 80], [(a, b, c, "") for a, b, c in slots],
               notes="Paste a public link or a file name. Blank = upload later in the app.")
    for r in range(2, ws.max_row + 1): ws.cell(r, 1).font = B; ws.cell(r, 4).fill = PINK
    OUT.parent.mkdir(parents=True, exist_ok=True); wb.save(OUT); print("wrote", OUT)

if __name__ == "__main__":
    main()
