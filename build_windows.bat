@echo off
rem Builds NoBrokerImporter.exe on this PC. Free: no GitHub needed.
rem Needs Python 3.12 (https://www.python.org/downloads/ - tick "Add python.exe to PATH"). Double-click this file.
setlocal
cd /d "%~dp0"
echo === 1/5 Python environment
py -3.12 -m venv .buildenv 2>nul || python -m venv .buildenv || goto :err
call .buildenv\Scripts\activate.bat
python -m pip install --upgrade pip setuptools wheel || goto :err
echo === 2/5 Libraries (a few minutes the first time)
pip install -r desktop\requirements.txt || goto :err
pip install --no-deps rapidocr-onnxruntime==1.2.3 || goto :err
echo === 3/5 Search model
if not exist desktop\models\minilm\model.onnx (
  powershell -NoProfile -Command "Invoke-WebRequest -Uri https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz -OutFile minilm.tar.gz; New-Item -ItemType Directory -Force desktop\models\minilm | Out-Null; tar -xzf minilm.tar.gz -C desktop\models\minilm --strip-components=1 onnx/model.onnx onnx/tokenizer.json; Remove-Item minilm.tar.gz" || goto :err
)
echo === 4/5 Building the exe
cd desktop
pyinstaller --noconfirm NoBrokerImporter.spec || goto :err
cd ..
echo === 5/5 Done
if not exist "%USERPROFILE%\Desktop\NoBrokerImporter.exe" copy /y desktop\dist\NoBrokerImporter.exe "%USERPROFILE%\Desktop\" >nul
copy /y desktop\dist\NoBrokerImporter.exe "%USERPROFILE%\Desktop\NoBrokerImporter.exe" >nul
echo.
echo Your app is on the Desktop: NoBrokerImporter.exe
pause
exit /b 0
:err
echo.
echo Something failed - copy the text above and send it to Claude.
pause
exit /b 1
