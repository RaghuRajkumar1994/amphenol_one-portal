@echo off
title MASTER_CONTROL_PROMPT
color 0A
:: Disable Close (X) button with redraw and retry logic
powershell -Command "$p='[DllImport("user32.dll")]public static extern IntPtr GetSystemMenu(IntPtr h,bool b);[DllImport("user32.dll")]public static extern bool DeleteMenu(IntPtr m,uint p,uint f);[DllImport("user32.dll")]public static extern bool DrawMenuBar(IntPtr h);[DllImport("kernel32.dll")]public static extern IntPtr GetConsoleWindow();'; $t=Add-Type -MemberDefinition $p -Name 'Win32' -PassThru; $h=$t::GetConsoleWindow(); for($i=0; $i -lt 10; $i++){ $m=$t::GetSystemMenu($h,$false); if($m -ne 0){ $t::DeleteMenu($m,0xF060,0); $t::DrawMenuBar($h); break; } Start-Sleep -Milliseconds 200; }"
cls
cd /d "%~dp0"
echo Starting Amphenol Dashboard and Worker Server...
start conhost.exe python app.py
echo Launching Worker Server...
pushd v12
start conhost.exe python server.py
popd
:loop
echo.
set /p code=ENTER PASSCODE TO SHUTDOWN SYSTEM: 
if "%code%"=="7248" goto shutdown
echo [!] INCORRECT CODE. Access Denied.
goto loop
:shutdown
echo [!] Shutting down servers...
taskkill /FI "WINDOWTITLE eq AMPHENOL_DASHBOARD" /T /F >nul 2>&1
taskkill /FI "WINDOWTITLE eq AMPHENOL_WORKER_SERVER" /T /F >nul 2>&1
del "%~f0" & exit
