# fsm_base.py
class BaseFSM:
    def __init__(self, context, doctor_db, appointment_db):
        self.state = 'initial'
        self.slots = {}
        self.context = context
        self.doctor_db = doctor_db
        self.appointment_db = appointment_db
        
    def handle_intent(self, intent, text):
        """Initial handling of an intent that activates this FSM"""
        # Override in subclasses
        return self.get_response()
        
    def resume(self, text):
        """Continue the conversation with the user input"""
        # Override in subclasses
        return self.get_response()
        
    def is_complete(self):
        """Check if the FSM has completed its flow"""
        return self.state == 'complete'
        
    def get_response(self):
        """Get the appropriate response for the current state"""
        # Override in subclasses
        return {"text": "Base FSM response", "video_segments": []}
        
    def format_response(self, text, video_segments=None):
        """Format the response with text and optional video segments"""
        if video_segments is None:
            video_segments = []
            
        return {
            "text": text,
            "video_segments": video_segments
        }
        
    def get_doctor_segment_id(self, doctor_name):
        """Get the audio clip ID for a doctor name"""
        if isinstance(doctor_name, dict):
            name = doctor_name.get("full_name", "")
        else:
            name = str(doctor_name)
            
        if "Smith" in name:
            return "DR1"
        elif "Patel" in name:
            return "DR2"
        elif "Johnson" in name:
            return "DR3"
        elif "Miller" in name:
            return "DR4"
        elif "Chen" in name:
            return "DR5"
        return None
        
    def get_time_segment_id(self, time_str):
        """Get the audio clip ID for an appointment time"""
        if not time_str:
            return None
            
        # Convert "2:15 PM" format to "T1415" format
        time_str = time_str.replace(" ", "").upper()
        
        # Extract hours and minutes
        parts = time_str.replace(":", "").replace("AM", "").replace("PM", "")
        if len(parts) == 3:  # e.g. "130" (1:30)
            hour, minute = int(parts[0]), int(parts[1:])
        elif len(parts) == 4:  # e.g. "1030" (10:30)
            hour, minute = int(parts[:2]), int(parts[2:])
        else:
            return None
            
        # Adjust for PM
        if "PM" in time_str and hour < 12:
            hour += 12
            
        # Format as T0800, T1445, etc.
        return f"T{hour:02d}{minute:02d}"
        
    def validate_doctor_name(self, name):
        """Validate and format doctor name"""
        doctor = self.doctor_db.get_doctor(name)
        if doctor:
            return doctor
        return None
        
    def verify_appointment(self, patient_name, doctor_name):
        """Verify patient appointment"""
        return self.appointment_db.verify_appointment(patient_name, doctor_name)