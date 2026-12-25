@echo off
rem Instala a aba do aro e o cadastro do dispositivo no SimHub. Com /s, nao espera uma tecla no fim.
setlocal
set "SH=%SIMHUB_INSTALL_PATH%"
if "%SH%"=="" set "SH=%ProgramFiles(x86)%\SimHub\"
set "DLL=%~dp0bin\Release\net48\OnTrackAro.dll"
set "DEV=%SH%DevicesDefinitions\User\OnTrackAro"

if not exist "%SH%SimHubWPF.exe" (
  echo SimHub nao encontrado em "%SH%".
  goto erro
)
if not exist "%DLL%" (
  echo Falta compilar. Nesta pasta, rode: dotnet build -c Release
  goto erro
)
tasklist /fi "imagename eq SimHubWPF.exe" 2>nul | find /i "SimHubWPF.exe" >nul
if not errorlevel 1 (
  echo O SimHub esta aberto. Feche-o, inclusive no icone perto do relogio, e rode de novo. Nada foi instalado.
  goto erro
)

copy /y "%DLL%" "%SH%OnTrackAro.dll" >nul
if errorlevel 1 goto copia
if not exist "%DEV%" mkdir "%DEV%"
copy /y "%~dp0dispositivo\device.json" "%DEV%\device.json" >nul
if errorlevel 1 goto copia
rem A foto do aro na lista de dispositivos
copy /y "%~dp0dispositivo\thumbnail.png" "%DEV%\thumbnail.png" >nul
if errorlevel 1 goto copia

echo Instalado. Abra o SimHub, va em Devices e adicione o "OnTrack Aro".
if /i not "%~1"=="/s" pause
exit /b 0

:copia
echo Nao consegui copiar para "%SH%".
:erro
if /i not "%~1"=="/s" pause
exit /b 1
