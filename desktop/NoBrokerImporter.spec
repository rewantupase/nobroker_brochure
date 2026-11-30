# PyInstaller recipe for the desktop app (Windows .exe and macOS .app). Build from the desktop folder:
#   pyinstaller --noconfirm NoBrokerImporter.spec
# On GitHub: .github/workflows/windows-app.yml (Windows) and .github/workflows/mac-app.yml (macOS).
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs
pw_datas, pw_bins, pw_hidden = collect_all("playwright")   # Playwright drives the installed Edge / Chrome (no browser bundled)
datas = [("static", "static"), ("../web", "web")] + collect_data_files("pdfminer") + collect_data_files("pypdfium2") + collect_data_files("pypdfium2_raw")
datas += collect_data_files("tabula")   # tabula-py's Java .jar (used only when Java is installed)
mu_datas, mu_bins, mu_hidden = collect_all("pymupdf")
binaries = collect_dynamic_libs("pypdfium2_raw") + pw_bins + mu_bins
datas += pw_datas + mu_datas
a = Analysis(["nb_importer.py"], pathex=["../brochure", ".."], datas=datas, binaries=binaries,
             hiddenimports=pw_hidden + mu_hidden + ["pdf_extractor", "pdf_extractor.pipeline", "pdf_extractor.extract_text", "pdf_extractor.extract_images",
                                                    "pdf_extractor.extract_tables", "pdf_extractor.common", "pandas", "tabula", "import_builder", "openpyxl", "bs4", "pypdfium2", "pypdfium2_raw"], excludes=["tkinter", "matplotlib", "numpy.tests", "pandas.tests", "IPython", "jupyter"])
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    # macOS: a normal app bundle. It has no window: it starts the studio in the default browser and stays in the
    # background (no Dock icon, LSUIElement); "Quit" in the studio stops it.
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NoBrokerBrochure", console=False, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="NoBrokerBrochure")
    app = BUNDLE(coll, name="NoBroker Brochure.app", icon="nobroker.icns", bundle_identifier="in.nobroker.brochure",
                 info_plist={"CFBundleShortVersionString": "1.0.0", "CFBundleDisplayName": "NoBroker Brochure",
                             "LSUIElement": True, "NSHighResolutionCapable": True, "LSMinimumSystemVersion": "11.0"})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="NoBrokerImporter", icon="nobroker.ico",
              console=True, upx=False, runtime_tmpdir=None)
