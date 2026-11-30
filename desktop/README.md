# NoBroker Brochure desktop app (Windows and macOS)

## macOS
Download from https://github.com/rewantupase/nobroker_brochure/releases/tag/mac-latest :
`NoBrokerBrochure-mac-apple-silicon.zip` for M1/M2/M3/M4 Macs, `NoBrokerBrochure-mac-intel.zip` for older Intel Macs
(Apple menu > About This Mac shows which). Unzip, drag **NoBroker Brochure** to Applications.
First launch: the app is not signed by Apple, so right-click it > Open > Open (on macOS 15: if it is blocked, System Settings >
Privacy & Security > "Open Anyway"). It opens the studio in your browser and runs in the background (no Dock icon);
**Quit** at the bottom left of the studio stops it. The built-in browser needs Google Chrome or Microsoft Edge installed.
Settings: ~/Library/Application Support/NoBroker Brochure Importer. Imports: Documents/NoBroker Imports.

# Windows

One file, `NoBrokerImporter.exe`. Double-click it: a small window opens (keep it open while you work) and the app opens in your browser.

It opens the **Brochure Studio**, the same as the website and the Android app (Excel or .zip upload, photos, Text editing, six designs,
PDF download), with **Import builder brochure** fully working: search by name (with the search API keys from Settings, else DuckDuckGo),
Preview of each PDF, links, PDF files, "only floor plans". The app's local server does the web access the browser cannot do.
Links at the bottom left: **Settings** and **Classic importer** (the earlier import screens below, still using the older Python rules).

1. **Search the web**: type the building name (and city). Pick a brochure PDF from the list, or import the best match.
2. **Use a PDF**: upload the builder's brochure PDF, or paste a link to the PDF or to the builder's project page.
3. **Only floor plans**: upload your own Excel plus the builder's PDF: the floor plans, carpet areas and masterplan are added, your homes and prices stay.

Every import gives one **.zip** (brochure Excel + pictures + a report of what was found). On the brochure website (Vercel), click
**Upload Excel** and choose that .zip: the text and pictures land in the brochure. Fill in what is missing there and download the PDF.

Imports are saved in `Documents\NoBroker Imports`. Settings (website address, search API keys) are saved in `%APPDATA%\NoBroker Brochure Importer`.

## Search APIs (Settings page)
Free by default: DuckDuckGo, no key. Optional, used first when filled in: Serper (`SERPER_API_KEY`), Google Programmable Search
(`GOOGLE_API_KEY` + `GOOGLE_CX`), Brave Search (`BRAVE_API_KEY`), your own SearXNG server (`SEARXNG_URL`).

## Getting the .exe
GitHub builds it on a Windows machine and puts it on the release **importer-latest**:
https://github.com/rewantupase/nobroker_brochure/releases/tag/importer-latest (download `NoBrokerImporter.exe`).
It is rebuilt on every push that changes `desktop/` or `brochure/import_builder.py`, or from the Actions tab > "Windows app" > "Run workflow".

Build it yourself on Windows (Python 3.12):
```
pip install -r desktop\requirements.txt
cd desktop
pyinstaller --noconfirm NoBrokerImporter.spec
```
The result is `desktop\dist\NoBrokerImporter.exe`. Windows SmartScreen may warn the first time because the exe is not code-signed:
"More info" > "Run anyway" (signing needs a code-signing certificate).

Builder brochures are the builder's copyrighted material: use them with permission.
