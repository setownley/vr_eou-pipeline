CD "C:\Users\steph\OneDrive\Documents\Digital Recptionist Project\Intent_dialog_test"

python -m venv .venv

.venv\Scripts\Activate.ps1

pip install -r requirements.txt

python voice_receptionist.py

python -m http.server 8080