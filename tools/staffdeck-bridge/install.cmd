@echo off
setlocal EnableDelayedExpansion
title StaffDeck Bridge Installer

set "PKG_DIR=%~dp0"
set "BRIDGE_DIR=%USERPROFILE%\.workbuddy\bridge"
set "MCP_JSON=%USERPROFILE%\.workbuddy\mcp.json"

echo.
echo  ============================================
echo   StaffDeck Bridge Installer
echo  ============================================
echo.

if not exist "%PKG_DIR%bridge.config" (
  echo  [ERROR] bridge.config not found next to this script.
  echo          Ask your admin for the complete package.
  echo.
  pause
  exit /b 1
)

set "BASE_URL="
set "API_KEY="
set "MACHINE="
for /f "usebackq tokens=1,* delims==" %%A in ("%PKG_DIR%bridge.config") do (
  if not "%%A"=="" if not "%%B"=="" set "%%A=%%B"
)

if "%BASE_URL%"=="" (
  echo  [ERROR] BASE_URL missing in bridge.config
  pause
  exit /b 1
)
if "%API_KEY%"=="" (
  echo  [ERROR] API_KEY missing in bridge.config
  pause
  exit /b 1
)
if "%MACHINE%"=="" set "MACHINE=%COMPUTERNAME%"

echo  Server : %BASE_URL%
echo  Key    : %API_KEY:~0,12%...
echo  Machine: %MACHINE%
echo.

set "NODE_EXE="
if exist "%USERPROFILE%\.workbuddy\binaries\node\versions\current" (
  set /p NODE_VER=<"%USERPROFILE%\.workbuddy\binaries\node\versions\current"
  if exist "%USERPROFILE%\.workbuddy\binaries\node\versions\!NODE_VER!\node.exe" (
    set "NODE_EXE=%USERPROFILE%\.workbuddy\binaries\node\versions\!NODE_VER!\node.exe"
  )
)

if not defined NODE_EXE (
  for /d %%D in ("%USERPROFILE%\.workbuddy\binaries\node\versions\*") do (
    if exist "%%D\node.exe" if not defined NODE_EXE set "NODE_EXE=%%D\node.exe"
  )
)

if not defined NODE_EXE (
  for /f "delims=" %%N in ('where node 2^>nul') do if not defined NODE_EXE set "NODE_EXE=%%N"
)

if not defined NODE_EXE (
  echo  [ERROR] Node.js not found.
  echo          Install WorkBuddy first, then run this again.
  pause
  exit /b 1
)
echo  Node   : %NODE_EXE%
echo.

echo  [1/4] Creating bridge folder...
if not exist "%BRIDGE_DIR%" mkdir "%BRIDGE_DIR%"
if not exist "%BRIDGE_DIR%" (
  echo  [ERROR] Cannot create %BRIDGE_DIR%
  pause
  exit /b 1
)

echo  [2/4] Copying files...
copy /Y "%PKG_DIR%server.js" "%BRIDGE_DIR%\server.js" >nul
copy /Y "%PKG_DIR%merge-mcp.js" "%BRIDGE_DIR%\merge-mcp.js" >nul
if not exist "%BRIDGE_DIR%\server.js" (
  echo  [ERROR] Copy failed.
  pause
  exit /b 1
)

echo  [3/4] Backing up and updating mcp.json...
if not exist "%MCP_JSON%" (
  echo  [WARN] mcp.json not found. Start WorkBuddy once, then run again.
  echo         Expected: %MCP_JSON%
  pause
  exit /b 1
)
"%NODE_EXE%" "%BRIDGE_DIR%\merge-mcp.js" "%MCP_JSON%" "%NODE_EXE%" "%BRIDGE_DIR%\server.js" "%BASE_URL%" "%API_KEY%" "%MACHINE%"
if errorlevel 1 (
  echo.
  echo  [ERROR] Failed to update mcp.json. A backup was kept.
  pause
  exit /b 1
)

echo  [4/4] Verifying connection...
"%NODE_EXE%" -e "const u=process.argv[1]+'/api/health';fetch(u).then(r=>r.json()).then(d=>{console.log('  Server health:',JSON.stringify(d));process.exit(0)}).catch(e=>{console.log('  [WARN] Cannot reach server:',e.message);process.exit(0)})" "%BASE_URL%"

echo.
echo  ============================================
echo   Done.
echo  ============================================
echo.
echo  Next steps:
echo    1. Quit WorkBuddy completely (tray icon too)
echo    2. Start WorkBuddy again
echo    3. Ask it: "What tasks do I have?"
echo.
pause
endlocal
