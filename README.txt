CD "D:\Intent_dialog_test"

python -m venv .venv

.venv\Scripts\Activate.ps1

# Activate the new environment
.venv310\Scripts\activate

pip install -r requirements.txt

python voice_receptionist.py

python dmr_test_server.py

python -m http.server 8080