#!/usr/bin/env python3
"""Generates a SAMPLE input workbook (fictional data) showing the expected schema, plus placeholder images."""
import random
from pathlib import Path
import openpyxl
D = Path(__file__).parent; (D / "images").mkdir(exist_ok=True); random.seed(3)

def svg(name, w, h, body, bg="#f6f3ef"):
    (D / "images" / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="{w}" height="{h}" fill="{bg}"/>{body}</svg>')
def towers():
    b = ""
    for i in range(6): b += f'<rect x="{80+i*120}" y="{260-i%3*40-60}" width="90" height="{200+i%3*40}" fill="#d9d4cc" stroke="#12182b"/>'
    return b + '<ellipse cx="400" cy="340" rx="90" ry="24" fill="#9ecbe6"/>'
svg("hero.svg", 900, 450, towers() + '<text x="20" y="430" font-size="16" fill="#5b6272">SAMPLE hero image</text>', "#e8eef3")
svg("site.svg", 800, 900, ''.join(f'<rect x="{80+(i%3)*220}" y="{100+(i//3)*220}" width="150" height="150" fill="#d9d4cc" stroke="#12182b"/><text x="{110+(i%3)*220}" y="{185+(i//3)*220}" font-size="18">T{i+1}</text>' for i in range(6)) + '<rect x="300" y="760" width="200" height="80" fill="#fde4e1" stroke="#d92d20"/><text x="340" y="808" font-size="16">Clubhouse</text>')
def plan(name, label):
    svg(name, 800, 600, f'<rect x="40" y="40" width="720" height="520" fill="#fff" stroke="#12182b" stroke-width="6"/><line x1="400" y1="40" x2="400" y2="560" stroke="#12182b" stroke-width="4"/><line x1="40" y1="300" x2="400" y2="300" stroke="#12182b" stroke-width="4"/><text x="60" y="80" font-size="20">Bedroom</text><text x="60" y="340" font-size="20">Bedroom</text><text x="440" y="80" font-size="20">Living &amp; Dining</text><text x="440" y="540" font-size="20">Kitchen</text><text x="300" y="590" font-size="14" fill="#5b6272">SAMPLE plan {label}</text>', "#fff")
for t in "ABC": plan(f"plan_{t}.svg", t)

wb = openpyxl.Workbook(); ws = wb.active; ws.title = "society"
ws.append(["key", "value"])
for k, v in dict(name="Sample Heights", locality="Whitefield", city="Bengaluru", tagline="A sample society with 12 towers and 15+ amenities", tagline_short="Sample society",
                 hero_image="images/hero.svg", site_plan_image="images/site.svg", project_age_yrs=8, project_size_acres=8, open_space_pct=78, towers=12, total_apartments=685,
                 school_name="Public School", school_km=3, hospital_name="City Hospital", hospital_km=2).items(): ws.append([k, v])
u = wb.create_sheet("units"); u.append(["unit_id", "tower", "floor", "bhk", "floor_plan_type", "area_sqft", "facing", "price_lac", "status"])
spec = {"A": (2, 1100, 95), "B": (3, 1640, 150), "C": (3, 1900, 185)}
n = 0
for t, (bhk, ar, pr) in spec.items():
    for i in range(random.randint(12, 20)):
        n += 1; u.append([f"T{random.randint(1,6)}-{random.randint(2,18)}0{random.randint(1,4)}", f"T{random.randint(1,6)}", random.randint(2, 18), bhk, t,
                          ar + random.randint(-20, 20), random.choice(["East", "West", "North", "South"]), round(pr * random.uniform(.95, 1.1), 1), "available"])
f = wb.create_sheet("floor_plans"); f.append(["floor_plan_type", "bhk", "plan_image", "rooms", "vastu"])
f.append(["A", 2, "images/plan_A.svg", "Living & Dining|18'0\" x 12'0\"|216;Master Bedroom|12'0\" x 12'0\"|144;Bedroom 2|11'0\" x 10'0\"|110;Kitchen|9'0\" x 8'0\"|72", "East-facing entrance; kitchen in south-east; master bedroom south-west."])
f.append(["B", 3, "images/plan_B.svg", "Living & Dining|22'0\" x 21'6\"|387;Master Bedroom|11'2\" x 12'9\"|142;Bedroom 2|12'0\" x 12'11\"|155;Bedroom 3|11'11\" x 12'0\"|143;Kitchen|9'4\" x 8'5\"|78", "West-facing entrance; kitchen in north-west; to be confirmed per unit."])
f.append(["C", 3, "images/plan_C.svg", "", ""])
a = wb.create_sheet("amenities"); a.append(["name", "category"])
for cat, items in {"Sports": ["Swimming pool", "Tennis court", "Basketball court", "Cricket net"], "Wellness": ["Gym", "Yoga deck", "Jogging track"], "Community": ["Clubhouse", "Party hall", "Co-working lounge", "Kids play area", "Amphitheatre"]}.items():
    for i in items: a.append([i, cat])
lo = wb.create_sheet("location"); lo.append(["category", "name", "time"])
for r in [["Metro", "Sample Metro Station", "7 min"], ["Malls", "Sample Mall", "5 min"], ["Schools", "Sample Public School", "9 min"], ["Hospitals", "Sample City Hospital", "6 min"], ["Highways", "Sample Expressway", "10 min"]]: lo.append(r)
nb = wb.create_sheet("nearby"); nb.append(["name", "locality", "image", "count_2bhk", "count_3bhk", "median_2bhk_lac"])
for r in [["Sample Park", "Whitefield", "", 14, 9, 110], ["Sample Gardens", "Varthur", "", 22, 11, 96], ["Sample Court", "Marathahalli", "", 8, 5, 125], ["Sample Residency", "Hoodi", "", 17, 12, 105]]: nb.append(r)
wb.save(D / "sample_society.xlsx"); print("wrote", D / "sample_society.xlsx")
