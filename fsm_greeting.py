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
            self.set_video_hint(["G1"])
        elif hour < 18:
            greeting = "Good afternoon!"
            self.set_video_hint(["G2"])
        else:
            greeting = "Good evening!"
            self.set_video_hint(["G3"])
            
        # Each greeting video includes the full welcome message
        return f"{greeting} Welcome to our clinic. How can I help you today?"
        
    def resume(self, text):
        """Resume greeting conversation"""
        # Greeting is a simple one-turn interaction
        self.state = 'complete'
        self.set_video_hint(["I8"])  # Generic help question
        return "How can I help you today?"