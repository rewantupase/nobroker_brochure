# PyInstaller recipe for the Windows app. Build:  pyinstaller desktop/NoBrokerImporter.spec
# (from the repository root, on Windows; the GitHub workflow .github/workflows/windows-app.yml does this)
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs
datas = [("static", "static"), ("../web", "web")] + collect_data_files("pdfminer") + collect_data_files("pypdfium2") + collect_data_files("pypdfium2_raw")
binaries = collect_dynamic_libs("pypdfium2_raw")
a = Analysis(["nb_importer.py"], pathex=["../brochure"], datas=datas, binaries=binaries,
             hiddenimports=["import_builder", "openpyxl", "bs4", "pypdfium2", "pypdfium2_raw"], excludes=["tkinter", "matplotlib", "numpy.tests"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="NoBrokerImporter", icon="nobroker.ico",
          console=True, upx=False, runtime_tmpdir=None)
