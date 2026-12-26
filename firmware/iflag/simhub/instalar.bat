@echo off
rem Instala o cadastro do iFlag no SimHub, com o perfil de marchas e bandeiras. Com /s, nao espera uma tecla no fim.
setlocal
set "SH=%SIMHUB_INSTALL_PATH%"
if "%SH%"=="" set "SH=%ProgramFiles(x86)%\SimHub\"
set "DEV=%SH%DevicesDefinitions\User\OnTrackIFlag"

if not exist "%SH%SimHubWPF.exe" (
  echo SimHub nao encontrado em "%SH%".
  goto erro
)
tasklist /fi "imagename eq SimHubWPF.exe" 2>nul | "%SystemRoot%\System32\find.exe" /i "SimHubWPF.exe" >nul
if not errorlevel 1 (
  echo O SimHub esta aberto. Feche-o, inclusive no icone perto do relogio, e rode de novo. Nada foi instalado.
  goto erro
)

if not exist "%DEV%" mkdir "%DEV%"
for %%F in (device.json defaults.json thumbnail.png) do (
  copy /y "%~dp0dispositivo\%%F" "%DEV%\%%F" >nul || goto copia
)

echo Instalado. Abra o SimHub, va em Devices e adicione o "OnTrack iFlag".
if /i not "%~1"=="/s" pause
exit /b 0

:copia
echo Nao consegui copiar para "%DEV%".
:erro
if /i not "%~1"=="/s" pause
exit /b 1
