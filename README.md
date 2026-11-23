# NoBroker resale brochure generator

Excel in, society-level PDF brochure out. Template is fixed; only data changes. Project context: `CLAUDE.md`.

```bash
pip install openpyxl jinja2          # plus node + playwright (chromium) for PDF
python3 sample_data/make_raymond.py   # workbook built from the Raymond Ten X Habitat brochure data
python3 brochure/build.py sample_data/raymond/raymond_ten_x_habitat.xlsx -o output/raymond_ten_x_habitat --style all
# --style rounded | sharp | wave | column | minimal | chevron | arc | numeral | organic | angular | fold | all  ->  output/<name>_<style>.pdf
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
Cover · Why use NoBroker · The Community · Masterplan & connectivity · Amenities (photos beside text) · per floor-plan type: layout + "what you get" overview · Similar societies · Thank you + NoBroker services.

## Optional inputs
- `society` keys: cover_image, hero_image, site_plan_image, back_image, developer, developer_logo, address, tagline, about_society, amenities_count (e.g. "50+"), nearby_note.
- `amenities.image`: photos sit beside their category (up to 3 category rows; extra categories fold into the last).
- `location` (category, name, time): shown on the masterplan page; the shortest time becomes the red highlight.
- `nearby`: count_Nbhk with from_Nbhk_lac (starting price) or median_Nbhk_lac (starting price = 75% of median), N = 1..5.

## Brand
Red `#FD3752`, ink `#222`, teal `#009587`, Source Sans 3; logo SVG, "Why" copy, stats and service icons from nobroker.in (`brochure/assets/`). Copy lives in `brochure/nobroker_content.json`; phone and email are placeholders. Brokerage saving uses `brokerage_rate` (default 1%).

## Styles
Eleven design options share the same data, pages and cover (`templates/_cover.html.j2`, `templates/cover.css`):
- `rounded`: soft rounded boxes.
- `sharp`: squares, triangles, diagonal cuts, vertical red section band.
- `wave`: flowing red/ink wave bands, wave-edged photos.
- `column`: red side column with vertical section name, beige panels, black-and-white photos.
- `minimal`: light grey paper, offset red frames behind B&W photos, thin red outlines, italic serif accents.
- `chevron`: chevron/arrow-cut photos, dot grids, hexagon number badges, bar headings.
- `arc`: big quarter-circle photo arcs, tinted corner arcs, two-tone headings.
- `numeral`: warm cream paper, outlined serif page numerals, sage blocks, serif headings.
- `organic`: charcoal and red blocks with big sweeping curves, serif headings.
- `angular`: dark ink with overlapping red triangles on corners and photos, condensed caps.
- `fold`: light pages crossed by translucent folded planes, hexagon badges, slate and red.
`rounded` and `sharp` are standalone templates. The other nine extend `templates/_base.html.j2` and only differ in `style.css` (which imports `templates/base.css`).
