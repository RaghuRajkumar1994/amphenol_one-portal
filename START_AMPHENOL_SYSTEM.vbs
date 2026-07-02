Set objShell = WScript.CreateObject("WScript.Shell")
Set objFSO = CreateObject("Scripting.FileSystemObject")

' Get the current directory path where this script is running
strPath = objFSO.GetParentFolderName(WScript.ScriptFullName)

' Create a temporary batch file to handle the loop and passcode verification logic reliably
batchFile = strPath & "\master_control.bat"
Set f = objFSO.CreateTextFile(batchFile, True)
f.WriteLine "@echo off"
f.WriteLine "title MASTER_CONTROL_PROMPT"
f.WriteLine "color 0A"
f.WriteLine ":: Disable Close (X) button with redraw and retry logic"
f.WriteLine "powershell -Command ""$p='[DllImport(""user32.dll"")]public static extern IntPtr GetSystemMenu(IntPtr h,bool b);[DllImport(""user32.dll"")]public static extern bool DeleteMenu(IntPtr m,uint p,uint f);[DllImport(""user32.dll"")]public static extern bool DrawMenuBar(IntPtr h);[DllImport(""kernel32.dll"")]public static extern IntPtr GetConsoleWindow();'; $t=Add-Type -MemberDefinition $p -Name 'Win32' -PassThru; $h=$t::GetConsoleWindow(); for($i=0; $i -lt 10; $i++){ $m=$t::GetSystemMenu($h,$false); if($m -ne 0){ $t::DeleteMenu($m,0xF060,0); $t::DrawMenuBar($h); break; } Start-Sleep -Milliseconds 200; }"""
f.WriteLine "cls"
f.WriteLine "cd /d ""%~dp0"""
f.WriteLine "echo Starting Amphenol Dashboard and Worker Server..."
f.WriteLine "start conhost.exe python app.py"
f.WriteLine "echo Launching Worker Server..."
f.WriteLine "pushd v12"
f.WriteLine "start conhost.exe python server.py"
f.WriteLine "popd"
f.WriteLine ":loop"
f.WriteLine "echo."
f.WriteLine "set /p code=ENTER PASSCODE TO SHUTDOWN SYSTEM: "
f.WriteLine "if ""%code%""==""7248"" goto shutdown"
f.WriteLine "echo [!] INCORRECT CODE. Access Denied."
f.WriteLine "goto loop"
f.WriteLine ":shutdown"
f.WriteLine "echo [!] Shutting down servers..."
f.WriteLine "taskkill /FI ""WINDOWTITLE eq AMPHENOL_DASHBOARD"" /T /F >nul 2>&1"
f.WriteLine "taskkill /FI ""WINDOWTITLE eq AMPHENOL_WORKER_SERVER"" /T /F >nul 2>&1"
f.WriteLine "del ""%~f0"" & exit"
f.Close

' Run the master control batch file forced into the standard Windows Console Host (conhost)
objShell.Run "conhost.exe cmd.exe /c """ & batchFile & """", 1, False