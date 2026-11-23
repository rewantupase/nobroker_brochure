# NoBroker resale brochure generator

Excel in, society-level PDF brochure out. Template is fixed; only data changes. Project context: `CLAUDE.md`.

```bash
pip install openpyxl jinja2          # plus node + playwright (chromium) for PDF
python3 sample_data/make_raymond.py   # workbook built from the Raymond Ten X Habitat brochure data
python3 brochure/build.py sample_data/raymond/raymond_ten_x_habitat.xlsx -o output/raymond_ten_x_habitat
```

## Workbook sheets
| sheet | columns |
|---|---|
| `society` | key/value rows: name, locality, city, tagline, tagline_short, hero_image, site_plan_image, project_age_yrs, project_size_acres, open_space_pct, towers, total_apartments, school_name, school_km, hospital_name, hospital_km |
| `units` | unit_id, tower, floor, bhk, floor_plan_type, area_sqft, facing, price_lac, status (`available` only are shown) |
| `floor_plans` | floor_plan_type, bhk, plan_image, rooms (`Room\|dims\|sqft;Room\|dims\|sqft`), vastu |
| `amenities` | name, category |
| `location` | category, name, time (optional) |
| `highlights` | value, label: red circles on the community page (optional) |
| `features` | title, text (optional) |
| `gallery` | image, caption: up to 3 photos (optional) |
| `nearby` | name, locality, image, count_2bhk, count_3bhk, median_2bhk_lac |

Images: relative path (to the workbook) or http(s) URL. Missing image = placeholder, layout unchanged.

## Pages
Cover · Why NoBroker + About · The Community · Masterplan · Amenities · Location · Inside the homes · per floor-plan type: layout, details, available-homes list · Similar societies · Thank you.

Design: NoBroker white + red theme (`#FD3752`) in the style of nobroker.in: line-and-circle section heads, red outlined stat circles, grey bands, line icons, red CTAs. Logo: `brochure/assets/nobroker-logo.png` (201px wide, replace with a high-res or SVG logo for print). Optional `society` keys: cover_image, developer, developer_logo, society_logo, address, about_society, location_map, back_image, nearby_note. Unit list columns used when present: tower, parking.

## Placeholders to replace
- `brochure/nobroker_content.json`: phone, stats, about copy (marked placeholder).
- Why-page copy and About text in `nobroker_content.json` (marked placeholder).
- Nearby "2 BHK from" = 75% of the given median (25% below median, as briefed; to be confirmed).
