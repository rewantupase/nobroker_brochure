# PyInstaller recipe for the Windows app. Build:  pyinstaller desktop/NoBrokerImporter.spec
# (from the repository root, on Windows; the GitHub workflow .github/workflows/windows-app.yml does this)
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_dynamic_libs
pw_datas, pw_bins, pw_hidden = collect_all("playwright")   # Playwright drives the installed Microsoft Edge (no browser bundled)
datas = [("static", "static"), ("../web", "web")] + collect_data_files("pdfminer") + collect_data_files("pypdfium2") + collect_data_files("pypdfium2_raw")
binaries = collect_dynamic_libs("pypdfium2_raw") + pw_bins
datas += pw_datas
a = Analysis(["nb_importer.py"], pathex=["../brochure"], datas=datas, binaries=binaries,
             hiddenimports=pw_hidden + ["import_builder", "openpyxl", "bs4", "pypdfium2", "pypdfium2_raw"], excludes=["tkinter", "matplotlib", "numpy.tests"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="NoBrokerImporter", icon="nobroker.ico",
          console=True, upx=False, runtime_tmpdir=None)
