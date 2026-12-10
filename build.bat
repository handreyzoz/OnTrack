@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt || goto :erro
python -m PyInstaller --noconfirm --windowed --name OnTrack --icon ontrack.ico main.py || goto :erro
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" (
  echo.
  echo App pronto em dist\OnTrack\OnTrack.exe
  echo Para gerar o instalador, instale o Inno Setup 6 ^(jrsoftware.org^) e rode de novo.
  pause
  exit /b 0
)
for /f %%v in ('python -c "import ontrack; print(ontrack.__version__)"') do set VERSION=%%v
"%ISCC%" /DAppVersion=%VERSION% installer.iss || goto :erro
echo.
echo Instalador pronto: dist\OnTrack-Setup.exe
pause
exit /b 0
:erro
echo.
echo Falhou. Verifique se o Python esta instalado (python.org, marque "Add Python to PATH").
pause
exit /b 1
