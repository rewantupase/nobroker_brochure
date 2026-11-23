# NoBroker resale brochure generator

Excel in, society-level PDF brochure out. Template is fixed; only data changes. Project context: `CLAUDE.md`.

```bash
pip install openpyxl jinja2          # plus node + playwright (chromium) for PDF
python3 sample_data/make_sample.py   # writes a fictional sample workbook
python3 brochure/build.py sample_data/sample_society.xlsx   # -> output/sample_society.pdf
```

## Workbook sheets
| sheet | columns |
|---|---|
| `society` | key/value rows: name, locality, city, tagline, tagline_short, hero_image, site_plan_image, project_age_yrs, project_size_acres, open_space_pct, towers, total_apartments, school_name, school_km, hospital_name, hospital_km |
| `units` | unit_id, tower, floor, bhk, floor_plan_type, area_sqft, facing, price_lac, status (`available` only are shown) |
| `floor_plans` | floor_plan_type, bhk, plan_image, rooms (`Room\|dims\|sqft;Room\|dims\|sqft`), vastu |
| `amenities` | name, category |
| `nearby` | name, locality, image, count_2bhk, count_3bhk, median_2bhk_lac |

Images: relative path (to the workbook) or http(s) URL. Missing image = placeholder, layout unchanged.

## Pages
Cover · About + Why NoBroker · Society overview · Site plan · Amenities · 2 pages per floor-plan type (plan, details) · Nearby societies · Back cover.

## Placeholders to replace
- `brochure/nobroker_content.json`: phone, stats, about copy (marked placeholder).
- Colours/font in `brochure/templates/style.css` (NoBroker brand assets and real site styling could not be fetched from this environment).
- Nearby "2 BHK from" = 75% of the given median (25% below median, as briefed; to be confirmed).
