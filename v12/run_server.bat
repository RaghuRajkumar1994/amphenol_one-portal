@echo off
echo Installing requirements...
pip install -r requirements.txt

echo.
echo Starting Server...
echo Access the app at: http://localhost:5000
echo Or from another device at: http://[YOUR_PC_IP]:5000
echo.

python server.py
pause