# NoBroker resale brochure generator

Excel (+ images) in, society-level PDF brochure out. The default design is **signature**: the team's Canva
template rebuilt 1:1. Only text and images change per society. Project context: `CLAUDE.md`.

## Quick start (the team)
```bash
pip install -r requirements.txt        # plus Node + Playwright (Chromium) for PDF rendering
python3 brochure/app.py                # open http://localhost:5000
```
1. Click **Download blank input Excel** and fill it for the society (instructions are in its README sheet).
2. Upload it. The app lists every picture in the brochure, page by page, with its status:
   *From Excel link*, *From images folder*, *Uploaded* or *Missing*.
3. Upload any missing (or better) image straight onto its slot, e.g. "2 BHK floor plan".
4. Pick a design (default `signature`) and click **Generate brochure PDF**.

## Command line
```bash
python3 brochure/make_input_template.py      # -> input_template/NoBroker_brochure_input.xlsx
python3 brochure/build.py society.xlsx --style signature [--images folder]
```
Prints which image slots are still empty.

## Editing text by hand (HTML + CSS)
```bash
python3 brochure/build.py society.xlsx --html          # also writes output/<name>_signature_html/
# edit output/<name>_signature_html/brochure.html in any editor (text only; layout lives in style.css)
python3 brochure/html_to_pdf.py output/<name>_signature_html/brochure.html
```
The web app has the same as "Download editable HTML (zip)". Every variable text sits in a fixed box that
shrinks its text to fit (autofit.js), so longer names/values never push the design. Lists that still don't fit
drop items and show "+N more". `node brochure/check_layout.js <file.html>` lists any text spilling out of its box.

## How images are found (per slot)
1. Uploaded in the app
2. `images` sheet of the Excel: a public link (Google Drive "anyone with the link", Dropbox, any https image) or a file path
3. Links/paths in the other sheets (amenities.image, floor_plans.plan_image, ...)
4. A file named after the slot in an `images/` folder next to the Excel, e.g. `images/2bhk_layout.png`
5. Otherwise a placeholder (and the slot is reported as missing)

Slots: cover, society, masterplan, amenity_1..3, connectivity, <type>_layout, <type>_photo_1..3 (type = floor_plan_type
without spaces, e.g. 2bhk), nearby_1..4, thankyou. Downloaded links are cached in `output/.image_cache/`.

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
Twelve design options share the same data, pages and cover (`templates/_cover.html.j2`, `templates/cover.css`):
- `signature` (default): the team's Canva template, rebuilt 1:1 (`templates/signature/`, art in `assets/signature/`).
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

## Website (Brochure Studio)
`web/` is a browser-only version published as a claude.ai artifact: https://claude.ai/artifact/38McHV39qk4Ry57AFhViuv
Upload Excel + photos, live preview, download PDF (rendered in the browser) or one-file editable HTML. Same signature design; JS port of build.py in web/index.html.

## Four designs per page (website)
Every page type (cover, why NoBroker, society, masterplan, amenities, floor plan, home details, similar societies, thank you, back cover) exists in four designs: **Signature** (the team's Canva template, default), **Brandbook** (cream, red side band), **Minimal** (grey, serif accents), **Atelier** (warm paper, charcoal panels), **Profile** (diagonal cuts, hex badges), **Column** (red column, beige panels). The website applies one design to the whole brochure, or you can change a single page from the bar above the preview ("Compare all 6" shows the page in every design). Renderer: `web/studio.js` (layout tables per design) + `web/studio.css`.
Maps and floor plans are turned upright when landscape and sized to fill the page (website: auto, with a Turn button per slot; command line: Signature design, via PIL).

## Import from a builder brochure (`brochure/import_builder.py`)
Three ways in, all produce a workbook in our input format + `images/` + an `import_report` sheet (what was found, on which page, what is missing):
```bash
python3 brochure/import_builder.py --name "Raymond Ten X Habitat" --city Thane   # search the web, download the best brochure PDF
python3 brochure/import_builder.py --pdf brochure.pdf --name "..." --build        # upload/import a PDF and build the brochure
python3 brochure/import_builder.py --pdf brochure.pdf --only plans --into ours.xlsx  # partial: only floor plans, carpet areas, masterplan go into OUR workbook (units/prices stay ours; a copy `_imported.xlsx` is written)
```
Also in the local app (`python3 brochure/app.py`, "Or start from a builder brochure"). Everything is free: search uses DuckDuckGo with no key or sign up (or your own free SearXNG via `SEARXNG_URL`); `--url` also accepts the builder's project page and tries the brochure PDF links on it. Paid/keyed search APIs (`SERPER_API_KEY`, `GOOGLE_API_KEY`+`GOOGLE_CX`, `BRAVE_API_KEY`) are optional and only used if set. Google's result page itself is never scraped. A downloaded PDF is only used if it mentions the building name. Extraction is heuristic: always check the report and the pictures. Builder brochures are copyrighted: use with permission.

## Deploying the website (Vercel, free)
`vercel.json` serves the `web/` folder as a static site (no build step). The whole studio runs in the browser: Excel upload, photos, four designs, PDF download.
The Python tools (`brochure/app.py`, `build.py`, `import_builder.py`) are NOT deployed there: they need Chromium and poppler, which Vercel's serverless functions cannot run. Run them on a computer or a server with Docker.

## Website hosting (Cloudflare Pages, free)
The Brochure Studio (`web/`) is a static site: no build step, no server. Free on Cloudflare Pages (commercial use allowed,
unlimited bandwidth). Address: https://nobroker-brochure.pages.dev (after the first publish).

Option A, automatic from GitHub (recommended): add two repository secrets (Settings > Secrets and variables > Actions):
`CLOUDFLARE_API_TOKEN` (Cloudflare dashboard > My Profile > API Tokens > Create token > "Edit Cloudflare Workers" template,
or a custom token with Account > Cloudflare Pages > Edit) and `CLOUDFLARE_ACCOUNT_ID` (Workers & Pages overview, right side).
Then Actions > "Website (Cloudflare Pages)" > Run workflow. Every later change to `web/` publishes by itself.

Option B, no secrets: Cloudflare dashboard > Workers & Pages > Create > Pages > Connect to Git > this repository;
production branch `claude/sharp-knuth-h6u7qb` (or `main`), framework preset None, build command empty, build output
directory `web`.

Vercel also works (`vercel.json` serves `web/`), but Vercel's free Hobby plan is for non-commercial use only.


## One tab, many brochures (the easy Excel)
`input_template/NoBroker_brochures_one_tab.xlsx` (also the website's **Blank Excel** button) is ONE tab laid out as a form: every row is a field with a plain-English
hint and an example, and **every society is a column** (E, F, G ...). Only society name, area and city are required; leave anything else empty to skip it.
Home types (up to 4) take carpet area, homes available, price from/to, facing and a floor plan link; amenities and places nearby are typed in one cell each
("Name - 10 min"); similar societies (up to 3) and all the pictures are links (Google Drive "Anyone with the link", Dropbox or any https picture address).

- **Website / Windows / Mac / Android app:** upload the file, pick a society from the chips to preview it, or press **Make all N PDFs (.zip)** (one PDF per society + `report.txt` listing pictures still missing).
  The desktop and phone apps download the pictures from the links; a plain browser is not allowed to open most links, so upload the picture there.
- **Command line:** `python brochure/build.py --batch file.xlsx -o out/` writes `out/<society>_NoBroker_brochure.pdf` for every column (real vector PDFs, Signature design).
- The old multi-sheet workbook (society / units / floor_plans ...) still works (footer: "Blank Excel (old format)").
- Fields live in `brochure/batch_input.py` (one list drives the Excel, the Python reader and `web/batch_fields.js`); regenerate the template with `python brochure/make_batch_template.py`. `web/batch.js` must stay in step with `batch_input.py` (checked by converting the same file with both).
