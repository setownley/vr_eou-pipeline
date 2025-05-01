# fsm_information.py
from fsm_base import BaseFSM

class InformationFSM(BaseFSM):
    def __init__(self, context, doctor_db, appointment_db):
        super().__init__(context, doctor_db, appointment_db)
        self.state = 'identify_info'
        
    def handle_intent(self, intent, text):
        """Handle information intent"""
        return self.identify_info_request(text)
        
    def resume(self, text):
        """Resume information conversation"""
        if self.state == 'identify_info':
            return self.identify_info_request(text)
        elif self.state == 'follow_up':
            self.state = 'complete'
            return self.format_response(
                "Is there anything else you'd like to know about our services?",
                ["I7"]
            )
            
        return self.format_response(
            "How else can I help you today?",
            ["I8"]
        )
        
    def identify_info_request(self, text):
        """Identify which information the user is asking about"""
        text = text.lower()
        
        # Hours/schedule
        if any(word in text for word in ['hour', 'open', 'close', 'schedule', 'time']):
            self.state = 'follow_up'
            return self.format_response(
                "Our clinic is open Monday through Friday from 8 AM to 6 PM, and Saturdays from 9 AM to 1 PM. We're closed on Sundays and holidays.",
                ["I1"]
            )
            
        # Insurance
        elif any(word in text for word in ['insurance', 'cover', 'payment', 'pay']):
            self.state = 'follow_up'
            return self.format_response(
                "We accept most major insurance plans. For specific questions about coverage, please speak with our billing department at the front desk.",
                ["I2"]
            )
            
        # Wait time
        elif any(word in text for word in ['wait', 'long', 'take']):
            self.state = 'follow_up'
            return self.format_response(
                "The current estimated wait time is approximately 15-20 minutes. We appreciate your patience.",
                ["I3"]
            )
            
        # Billing
        elif any(word in text for word in ['bill', 'account', 'statement']):
            self.state = 'follow_up'
            return self.format_response(
                "For billing questions, please speak with our billing specialist at the front desk. They can help with statements, payments, and insurance claims.",
                ["I4"]
            )
            
        # Appointments
        elif any(word in text for word in ['appointment', 'schedule', 'book']):
            self.state = 'follow_up'
            return self.format_response(
                "To schedule a new appointment, please speak with our receptionist. You can also book appointments online through our patient portal.",
                ["I5"]
            )
            
        # Generic response
        else:
            self.state = 'follow_up'
            return self.format_response(
                "I can provide information about our hours, insurance, wait times, billing, and appointments. What specific information are you looking for?",
                ["I6"]
            )