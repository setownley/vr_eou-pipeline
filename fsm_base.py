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
        return "Base FSM response"
        
    def validate_doctor_name(self, name):
        """Validate and format doctor name"""
        doctor = self.doctor_db.get_doctor(name)
        if doctor:
            return doctor
        return None
        
    def verify_appointment(self, patient_name, doctor_name):
        """Verify patient appointment"""
        return self.appointment_db.verify_appointment(patient_name, doctor_name)