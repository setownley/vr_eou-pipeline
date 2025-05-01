# fsm_greeting.py
from fsm_base import BaseFSM

class GreetingFSM(BaseFSM):
    def __init__(self, context, doctor_db, appointment_db):
        super().__init__(context, doctor_db, appointment_db)
        self.state = 'greeting'
        
    def handle_intent(self, intent, text):
        """Handle greeting intent"""
        self.state = 'complete'
        
        # Check time of day for appropriate greeting
        import datetime
        hour = datetime.datetime.now().hour
        
        if hour < 12:
            greeting = "Good morning!"
            video_segment = ["G1"]
        elif hour < 18:
            greeting = "Good afternoon!"
            video_segment = ["G2"]
        else:
            greeting = "Good evening!"
            video_segment = ["G3"]
            
        # Each greeting video includes the full welcome message
        return self.format_response(
            f"{greeting} Welcome to our clinic. How can I help you today?",
            video_segment
        )
        
    def resume(self, text):
        """Resume greeting conversation"""
        # Greeting is a simple one-turn interaction
        self.state = 'complete'
        return self.format_response(
            "How can I help you today?",
            ["I8"]  # Generic help question
        )