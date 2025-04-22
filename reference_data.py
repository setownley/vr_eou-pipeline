# reference_data.py
import re
from utils.name_matching import fuzzy_match, normalize_name, name_similarity

class DoctorDatabase:
    def __init__(self):
        # Mock database of doctors
        self.doctors = {
            "smith": {"full_name": "Dr. Smith", "specialty": "General Practice"},
            "patel": {"full_name": "Dr. Patel", "specialty": "Cardiology"},
            "johnson": {"full_name": "Dr. Johnson", "specialty": "Pediatrics"},
            "miller": {"full_name": "Dr. Miller", "specialty": "Dermatology"},
            "chen": {"full_name": "Dr. Chen", "specialty": "Neurology"},
        }
    
    def get_doctor(self, name):
        """Get doctor by name with fuzzy matching"""
        print(f"DEBUG: Looking up doctor: '{name}'")
        
        # Better normalization to handle the issue
        normalized = name.lower().strip()
        
        # Check if it contains "dr" and extract just the name part
        if "dr." in normalized or "dr " in normalized or normalized.startswith("dr"):
            parts = re.split(r'dr\.?\s*', normalized)
            if len(parts) > 1:
                normalized = parts[1].strip()
        
        print(f"DEBUG: Normalized doctor name: '{normalized}'")
        
        # Exact match
        if normalized in self.doctors:
            print(f"DEBUG: Found exact match for '{normalized}'")
            return self.doctors[normalized]
            
        # Fuzzy match
        matched_name = fuzzy_match(normalized, self.doctors.keys())
        if matched_name:
            print(f"DEBUG: Found fuzzy match: '{normalized}' -> '{matched_name}'")
            return self.doctors[matched_name]
        
        print(f"DEBUG: No doctor match found for '{normalized}'")     
        return None
        
    def get_all_doctors(self):
        """Get list of all doctors"""
        return [details["full_name"] for details in self.doctors.values()]
        

class AppointmentDatabase:
    def __init__(self):
        # Mock database of appointments
        self.appointments = [
            {"patient_name": "John Smith", "doctor": "smith", "time": "10:00 AM"},
            {"patient_name": "Sarah Johnson", "doctor": "patel", "time": "11:30 AM"},
            {"patient_name": "Michael Brown", "doctor": "miller", "time": "2:15 PM"},
            {"patient_name": "Emily Davis", "doctor": "johnson", "time": "3:45 PM"},
        ]
    
    def verify_appointment(self, patient_name, doctor_name):
        """Verify if patient has appointment with doctor"""
        patient_name = normalize_name(patient_name)
        
        # Handle the case when doctor_name might be a dictionary
        if isinstance(doctor_name, dict):
            # If it's a doctor object from the database
            if "full_name" in doctor_name:
                # Extract the last name from full_name (e.g., "Dr. Miller" -> "miller")
                doc_parts = doctor_name["full_name"].split()
                if len(doc_parts) > 1:
                    doctor_str = doc_parts[-1].lower()
                else:
                    doctor_str = doc_parts[0].lower()
            else:
                # Try to get a key that might be used in the appointments db
                doctor_str = next(iter(doctor_name.values())).lower() if doctor_name else ""
        else:
            # Normal string case
            doctor_str = doctor_name
        
        # Now normalize the string version
        doctor_str = doctor_str.lower().replace("dr.", "").replace("doctor", "").strip()
        
        for appt in self.appointments:
            if (name_similarity(patient_name, appt["patient_name"]) > 0.8 and
                    doctor_str == appt["doctor"]):
                return appt
                
        return None