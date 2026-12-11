@echo off
setlocal
cd /d "%~dp0"
rem "build.bat nopause" termina sem esperar uma tecla (usado pela tarefa do VS Code)
set NOPAUSE=
if /i "%~1"=="nopause" set NOPAUSE=1
python -m pip install -r requirements.txt || goto :erro_python
python -m PyInstaller --noconfirm --windowed --name OnTrack --icon ontrack.ico --add-data "ontrack\ui\volante.png;ontrack\ui" --add-data "ontrack\ui\assets;ontrack\ui\assets" main.py || goto :erro
set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LocalAppData%\Programs\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" (
  echo.
  echo App pronto em dist\OnTrack\OnTrack.exe
  echo Para gerar o instalador, instale o Inno Setup 6 ^(jrsoftware.org^) e rode de novo.
  goto :fim
)
set VERSION=
for /f %%v in ('python -c "import ontrack; print(ontrack.__version__)"') do set VERSION=%%v
if not defined VERSION (
  echo.
  echo Nao foi possivel ler a versao em ontrack\__init__.py.
  goto :erro
)
"%ISCC%" /DAppVersion=%VERSION% installer.iss || goto :erro
echo.
echo Instalador pronto: dist\OnTrack-Setup.exe
goto :fim

:erro_python
echo.
echo Verifique se o Python esta instalado (python.org, marque "Add Python to PATH").
:erro
echo.
echo Falhou.
if not defined NOPAUSE pause
exit /b 1

:fim
if not defined NOPAUSE pause
exit /b 0
