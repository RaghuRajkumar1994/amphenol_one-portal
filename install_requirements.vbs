Set objShell = WScript.CreateObject("WScript.Shell")

' This command installs all necessary Python libraries for both the Dashboard (app.py) and the Worker Server (server.py)
strCommand = "cmd /c @echo off & echo === AMPHENOL SYSTEM PRE-REQUISITES INSTALLER === & echo. & " & _
             "echo Installing: Flask, SQLAlchemy, SocketIO, Eventlet, Pandas, NumPy, PyODBC, Psutil, OpenPyXL... & echo. & " & _
             "pip install flask flask-sqlalchemy flask-socketio eventlet pandas numpy pyodbc psutil openpyxl & " & _
             "echo. & echo Installation complete! You can now run the servers. & pause"
objShell.Run strCommand, 1, True