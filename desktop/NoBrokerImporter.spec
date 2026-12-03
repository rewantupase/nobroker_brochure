# PyInstaller recipe for the desktop app (Windows .exe and macOS .app). Build from the desktop folder:
#   pyinstaller --noconfirm NoBrokerImporter.spec
# On GitHub: .github/workflows/windows-app.yml (Windows) and .github/workflows/mac-app.yml (macOS).
import sys
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs
pw_datas, pw_bins, pw_hidden = collect_all("playwright")   # Playwright drives the installed Edge / Chrome (no browser bundled)
datas = [("static", "static"), ("../web", "web")] + collect_data_files("pdfminer") + collect_data_files("pypdfium2") + collect_data_files("pypdfium2_raw")
mu_datas, mu_bins, mu_hidden = collect_all("pymupdf")
wv_datas, wv_bins, wv_hidden = collect_all("webview")    # pywebview: the app window (Edge WebView2 on Windows, WebKit on macOS)
ox_datas, ox_bins, ox_hidden = collect_all("onnxruntime")   # semantic search model runtime
tk_datas, tk_bins, tk_hidden = collect_all("tokenizers")
oc_datas, oc_bins, oc_hidden = collect_all("rapidocr_onnxruntime")   # OCR for text drawn as pictures (models are inside the package)
cc_datas, cc_bins, cc_hidden = collect_all("curl_cffi")   # Chrome-like HTTP requests (curl-impersonate)
sh_datas, sh_bins, sh_hidden = collect_all("shapely")
pc_datas, pc_bins, pc_hidden = collect_all("pyclipper")
binaries = collect_dynamic_libs("pypdfium2_raw") + pw_bins + mu_bins + wv_bins + ox_bins + tk_bins + oc_bins + sh_bins + pc_bins + cc_bins
datas += pw_datas + mu_datas + wv_datas + ox_datas + tk_datas + oc_datas + sh_datas + pc_datas + cc_datas
import os
if os.path.isfile("models/minilm/model.onnx"): datas += [("models/minilm", "models/minilm")]   # all-MiniLM-L6-v2, put there by the build workflow (not in git)
a = Analysis(["nb_importer.py"], pathex=["../brochure", ".."], datas=datas, binaries=binaries,
             hiddenimports=pw_hidden + mu_hidden + wv_hidden + ox_hidden + tk_hidden + oc_hidden + sh_hidden + pc_hidden + cc_hidden + ["semantic", "ai_extract", "numpy", "cv2", "yaml", "pdf_extractor.ocr_text", "pdf_extractor.pymupdf_text"] + (["clr", "clr_loader"] if sys.platform == "win32" else []) + ["webview", "pdf_extractor", "pdf_extractor.pipeline", "pdf_extractor.pymupdf_text", "pdf_extractor.extract_text", "pdf_extractor.extract_images",
                                                    "pdf_extractor.extract_tables", "pdf_extractor.common", "pandas", "import_builder", "openpyxl", "bs4", "pypdfium2", "pypdfium2_raw"], excludes=["tkinter", "matplotlib", "numpy.tests", "pandas.tests", "IPython", "jupyter"])
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    # macOS: a normal app bundle with its own window (WebKit) and Dock icon; closing the window quits the app.
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="NoBrokerBrochure", console=False, upx=False)
    coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="NoBrokerBrochure")
    app = BUNDLE(coll, name="NoBroker Brochure.app", icon="nobroker.icns", bundle_identifier="in.nobroker.brochure",
                 info_plist={"CFBundleShortVersionString": "1.0.0", "CFBundleDisplayName": "NoBroker Brochure",
                             "NSHighResolutionCapable": True,
                             "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True}, "LSMinimumSystemVersion": "11.0"})
else:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="NoBrokerImporter", icon="nobroker.ico",
              console=False, upx=False, runtime_tmpdir=None)   # a window app: no black console window
