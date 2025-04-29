@echo off
setlocal

rem Set the base directory
set BASE_DIR=C:\Users\steph\OneDrive\Documents\Digital Recptionist Project\Intent_dialog_test

rem Launch PowerShell window 1: Run HTTP Server
start powershell -NoExit -Command "cd '%BASE_DIR%'; .venv\Scripts\Activate.ps1; python -m http.server 8080"

rem Launch PowerShell window 2: Run dmr_test_server.py
start powershell -NoExit -Command "cd '%BASE_DIR%'; .venv\Scripts\Activate.ps1; python dmr_test_server.py"

rem Launch PowerShell window 3: Run voice_receptionist.py
start powershell -NoExit -Command "cd '%BASE_DIR%'; .venv\Scripts\Activate.ps1; python voice_receptionist.py"

endlocal