#!/usr/bin/env python3
"""Builds a workbook from the data in the NoBroker x Raymond Ten X Habitat brochure (units, amenities, location).
Floor-plan images and room dimensions are not in that brochure, so floor plans show placeholders.
The `nearby` rows are ILLUSTRATIVE placeholders: replace with NoBroker inventory."""
from pathlib import Path
import openpyxl
D = Path(__file__).parent / "raymond"
units = """1 BHK,10,480,East,Car+bike,98
1 BHK,41,620,East,Car,100
1 BHK,36,513,East,Car+bike,105
1 BHK,19,650,East,Car+bike,105
1 BHK,39,408,,Car+bike,115
1 BHK,18,583,North,Car+bike,115
2 BHK,39,500,East,Car,110
2 BHK,26,559,West,Car+bike,110
2 BHK,26,750,East,Car,118
2 BHK,3,515,North,Car,120
2 BHK,5,565,,Car,130
2 BHK,18,900,North,Car+bike,132
2 BHK,38,650,East,Car+bike,140
2 BHK,37,550,N-East,Car+bike,145
2 BHK,30,900,East,Car,150
2 BHK,11,833,N-East,Car+bike,150
2 BHK,30,670,West,Car+bike,150
2 BHK,5,505,N-East,Car+bike,155
2 BHK,5,850,North,Car,155
2 BHK,19,680,North,Car,155
2 BHK,24,819,N-East,Car+bike,160
2 BHK,39,800,West,Car+bike,160
2 BHK,14,740,East,Car+bike,160
2 BHK,36,800,East,Car,165
2 BHK,17,1040,East,Car+bike,165
2 BHK,40,635,South,Car+bike,165
2 BHK,38,773,West,Car,165
2 BHK,5,635,East,Car,165
2 BHK,15,635,South,Car,168
2 BHK,4,990,East,Car+bike,170
2 BHK,7,850,East,Car,170
2 BHK,19,644,East,Car+bike,170
2 BHK,16,635,N-East,Car,175
2 BHK,13,700,East,Car,175
2 BHK,21,720,East,Car+bike,175
2 BHK,4,800,North,Car+bike,180
2 BHK,41,710,,Car,180
2 BHK,32,795,East,Car+bike,180
2 BHK,35,720,East,Car+bike,190
2 BHK,10,1050,East,Car+bike,195""".splitlines()
wb = openpyxl.Workbook(); ws = wb.active; ws.title = "society"
ws.append(["key", "value"])
for k, v in dict(
    name="Raymond Ten X Habitat", locality="Thane West", city="Mumbai Metropolitan Region", developer="Raymond Realty",
    address="Pokhran Road No. 1, J K Gram, Thane West 400606",
    tagline="A township that breathes.",
    about_society="Ten X Habitat is a gated community on Pokhran Road, Thane West. It blends sustainable design with modern architecture, with quick access to the Eastern Express Highway, Ghodbunder Road and the Mumbai-Nashik Highway.",
    cover_image="images/cover.jpg", hero_image="images/tower.jpg", site_plan_image="images/masterplan.jpg", back_image="images/back.jpg",
    developer_logo="images/raymond_logo.png", society_logo="images/tenx_logo.png",
    amenities_count="50+",
    nearby_note="Illustrative cards. Replace with NoBroker inventory.").items(): ws.append([k, v])
h = wb.create_sheet("highlights"); h.append(["value", "label"])
for r in [["14", "acres of planned, gated development"], ["1,500", "trees in the central landscaping"], ["50+", "amenities for every age group"], ["25,000", "sq ft clubhouse with pool, courts and studios"]]: h.append(r)
ft = wb.create_sheet("features"); ft.append(["title", "text"])
for r in [["Natural light", "Homes planned for daylight and cross-ventilation."], ["Smart layouts", "Space-efficient 1 BHK and 2 BHK homes."], ["Vaastu-friendly", "Unit entries as per Vaastu, with 9'6\" ceilings."]]: ft.append(r)
g = wb.create_sheet("gallery"); g.append(["image", "caption"])
for r in [["images/living.jpg", "Living room"], ["images/kitchen.jpg", "Kitchen"], ["images/bedroom.jpg", "Bedroom"]]: g.append(r)
u = wb.create_sheet("units"); u.append(["unit_id", "floor", "bhk", "floor_plan_type", "area_sqft", "facing", "parking", "price_lac", "status"])
for i, l in enumerate(units, 1):
    t, fl, ar, fc, pk, pr = l.split(","); u.append([f"#{i}", int(fl), int(t[0]), t, int(ar), fc or None, pk, int(pr), "available"])
f = wb.create_sheet("floor_plans"); f.append(["floor_plan_type", "bhk", "plan_image", "rooms", "vastu"])
f.append(["1 BHK", 1, None, None, "Unit entries as per Vaastu. Ask us for the facing of a specific home."])
f.append(["2 BHK", 2, None, None, "Unit entries as per Vaastu. Ask us for the facing of a specific home."])
a = wb.create_sheet("amenities"); a.append(["name", "category", "image"])
photos = {"Tennis courts": "images/am_tennis.jpg", "Hammock garden": "images/am_hammock.jpg", "Jogging track": "images/am_jogging.jpg", "Senior plaza": "images/am_senior.jpg"}
for cat, items in {"Sports": ["Tennis courts", "Swimming pool", "Cricket practice pitch", "Cycling track", "Skate rink", "Jogging track"],
                   "Wellness": ["Gymnasium", "Yoga & meditation zone", "Reflexology path", "Butterfly garden", "Hammock garden"],
                   "Community": ["Music & dance zone", "Arts & crafts zone", "Central library", "Senior plaza", "25,000 sq ft clubhouse"]}.items():
    for i in items: a.append([i, cat, photos.get(i)])
lo = wb.create_sheet("location"); lo.append(["category", "name", "time"])
for cat, items in {"Metro": [("Majiwada Junction", 2), ("Cadbury Junction", 3), ("Teenhath Naka", 7), ("Thane Station", 10)],
                   "Malls": [("Lake Shore Mall", 2), ("Korum Mall", 5), ("R Mall", 12), ("Hypercity", 17)],
                   "Schools": [("Singhania School (Smt. Sulochanadevi)", 5), ("Lodha World School", 9), ("Singhania School (Smt. Sunitidevi)", 10), ("C.P. Goenka International", 12)],
                   "Hospitals": [("Jupiter Hospital", 2), ("Bethany Hospital", 10), ("Titan Hospital", 10)],
                   "Highways": [("Mulund via Eastern Express Highway", 2), ("Kalyan-Bhiwandi via Mumbai-Nashik Highway", 5), ("Borivali via Ghodbunder Road", 10)]}.items():
    for n, t in items: lo.append([cat, n, f"{t} min"])
nb = wb.create_sheet("nearby"); nb.append(["name", "locality", "image", "count_2bhk", "from_2bhk_lac", "count_3bhk", "from_3bhk_lac", "count_4bhk", "from_4bhk_lac"])
for r in [["Nearby Society A", "Thane West", None, 18, 112, 7, 185, 2, 310], ["Nearby Society B", "Ghodbunder Road", None, 24, 101, 12, 160, None, None],
          ["Nearby Society C", "Majiwada", None, 11, 128, 6, 205, 3, 340], ["Nearby Society D", "Kolshet Road", None, 15, 109, 9, 172, 1, 295]]: nb.append(r)
wb.save(D / "raymond_ten_x_habitat.xlsx"); print("wrote", D / "raymond_ten_x_habitat.xlsx")
