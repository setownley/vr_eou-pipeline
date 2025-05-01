# fsm_facilities.py
from fsm_base import BaseFSM

class FacilitiesFSM(BaseFSM):
    def __init__(self, context, doctor_db, appointment_db):
        super().__init__(context, doctor_db, appointment_db)
        self.state = 'identify_facility'
        
    def handle_intent(self, intent, text):
        """Handle facilities intent"""
        return self.identify_facility_request(text)
        
    def resume(self, text):
        """Resume facilities conversation"""
        if self.state == 'identify_facility':
            return self.identify_facility_request(text)
        elif self.state == 'follow_up':
            self.state = 'complete'
            return self.format_response(
                "Is there anything else you'd like to know about our facilities?",
                ["F7"]
            )
            
        return self.format_response(
            "How else can I help you today?",
            ["I8"]
        )
        
    def identify_facility_request(self, text):
        """Identify which facility the user is asking about"""
        text = text.lower()
        
        # Bathroom/restroom
        if any(word in text for word in ['bathroom', 'restroom', 'toilet']):
            self.state = 'follow_up'
            return self.format_response(
                "The restrooms are located down the hall to your left, just past the water fountain.",
                ["F1"]
            )
            
        # Parking
        elif any(word in text for word in ['park', 'parking', 'car']):
            self.state = 'follow_up'
            return self.format_response(
                "Patient parking is available in the main lot outside the entrance. It's free for the first 2 hours with validation.",
                ["F2"]
            )
            
        # Waiting area
        elif any(word in text for word in ['wait', 'waiting', 'seat']):
            self.state = 'follow_up'
            return self.format_response(
                "The main waiting area is right here. Please have a seat and the doctor will call you when it's your turn.",
                ["F3"]
            )
            
        # Cafeteria/food
        elif any(word in text for word in ['cafeteria', 'food', 'eat', 'coffee', 'vending']):
            self.state = 'follow_up'
            return self.format_response(
                "The cafeteria is on the second floor, open from 7 AM to 7 PM. There are also vending machines near the elevators.",
                ["F4"]
            )
            
        # Department locations
        elif any(word in text for word in ['department', 'floor', 'office', 'wing']):
            self.state = 'follow_up'
            return self.format_response(
                "Which department are you looking for? I can help you find General Practice, Cardiology, Pediatrics, Dermatology, or Neurology.",
                ["F5"]
            )
            
        # Generic response
        else:
            self.state = 'follow_up'
            return self.format_response(
                "I'm not sure which facility you're asking about. We have restrooms, parking, a cafeteria, and various medical departments. Which one do you need help finding?",
                ["F6"]
            )