# fsm_checkin.py
from fsm_base import BaseFSM
from utils.text_normalization import capitalize_name
from entity_extractor import extract_doctor_name
import re

class CheckInFSM(BaseFSM):
    def __init__(self, context, doctor_db, appointment_db):
        super().__init__(context, doctor_db, appointment_db)
        self.state = 'initial'
        self.appointment_found = False
        
    def handle_intent(self, intent, text):
        """Handle check-in intent"""
        # Extract doctor name from entities if present
        doctor_entity = None
        if 'doctor_name' in self.context.entities:
            doctor_entity = self.context.entities['doctor_name']
            doctor = self.validate_doctor_name(doctor_entity)
            if doctor:
                self.slots['doctor_name'] = doctor
                self.state = 'ask_name'
                # VIDEO SEGMENT C2 + DOCTOR NAME AUDIO
                return f"I see you're here to see {doctor['full_name']}. What's your name, please?"
        
        # Check if we already have a patient name in context
        if 'patient_name' in self.context.slot_values:
            self.slots['patient_name'] = self.context.slot_values['patient_name']
            
            # If we also have a doctor name, verify appointment
            if 'doctor_name' in self.slots:
                return self.verify_and_complete()
        
        # Standard flow - ask for doctor's name first if not specified
        self.state = 'ask_doctor'
        # VIDEO SEGMENT C1
        return "Great! I'll help you check in. Which doctor are you scheduled to see today?"
        
    def resume(self, text):
        """Continue the check-in conversation"""
        # Check for nonsense input
        if self._is_nonsense_input(text):
            return "I'm sorry, I don't understand. Please provide a clear response so I can help you check in."
        
        if self.state == 'ask_name':
            # Only capitalize the actual patient name
            patient_name = capitalize_name(text)
            self.slots['patient_name'] = patient_name
            # Store in context for persistence
            self.context.slot_values['patient_name'] = patient_name
            
            # If we already have doctor name, verify appointment
            if 'doctor_name' in self.slots:
                return self.verify_and_complete()
                
            # Otherwise ask for doctor
            self.state = 'ask_doctor'
            # VIDEO SEGMENT C4
            return f"Thanks, {patient_name}. Which doctor are you scheduled to see today?"
            
        elif self.state == 'ask_doctor':
            # Check if text contains "dr" and extract only the name part
            doctor_entity = None
            if 'dr' in text.lower() or 'doctor' in text.lower():
                doctor_entity = extract_doctor_name(text.lower())
            
            # Try to validate with extracted entity if available
            if doctor_entity:
                doctor = self.validate_doctor_name(doctor_entity)
            else:
                doctor = self.validate_doctor_name(text)
            
            if not doctor:
                return self._handle_unknown_doctor(text)
                
            self.slots['doctor_name'] = doctor
            
            # Make sure we have patient name before verifying
            if 'patient_name' in self.slots:
                return self.verify_and_complete()
                
            self.state = 'ask_name'
            # VIDEO SEGMENT C2 + DOCTOR NAME AUDIO
            return f"I see you're here to see {doctor['full_name']}. What's your name, please?"
            
        elif self.state == 'post_checkin':
            # Handle post-check-in questions
            if "wait" in text.lower() or "long" in text.lower():
                self.state = 'complete'
                # VIDEO SEGMENT C11
                return "The current wait time is approximately 15 minutes. Is there anything else you need to know?"
                
            elif "where" in text.lower() or "seat" in text.lower():
                self.state = 'complete'
                # VIDEO SEGMENT C12
                return "The waiting area is to your right. Please have a seat and the doctor will call you shortly."
                
            else:
                self.state = 'complete'
                # VIDEO SEGMENT C13
                return "Is there anything else you need help with today?"
                
        elif self.state == 'confirm_no_appointment':
            # Check if the user mentioned a different doctor
            doctor_entity = None
            if 'dr' in text.lower() or 'doctor' in text.lower():
                doctor_entity = extract_doctor_name(text.lower())
            
            if doctor_entity:
                # User is suggesting a different doctor
                doctor = self.validate_doctor_name(doctor_entity)
                if doctor:
                    # Update the doctor and try verifying again
                    self.slots['doctor_name'] = doctor
                    return self.verify_and_complete()
                else:
                    # New doctor name is also invalid
                    self.state = 'complete'
                    return f"I'm sorry, I couldn't find that doctor in our system either. Please speak with our receptionist for assistance."
            
            # Handle existing responses (yes/no)
            if any(word in text.lower() for word in ['yes', 'yeah', 'correct', 'sure']):
                self.state = 'complete'
                # VIDEO SEGMENT C10
                return "I'm sorry, I couldn't find your appointment. Please speak with our receptionist to resolve any appointment issues."
            else:
                self.state = 'complete'
                # VIDEO SEGMENT C10
                return "I apologize for the confusion. Please speak with our receptionist for assistance with your appointment."
                
        return "I'm sorry, I don't understand. Please provide a clear response so I can help you check in."
        
    def verify_and_complete(self):
        """Verify appointment and provide appropriate response"""
        # Check if we have both required fields
        if 'patient_name' not in self.slots:
            self.state = 'ask_name'
            return "What's your name, please?"
            
        if 'doctor_name' not in self.slots:
            self.state = 'ask_doctor'
            return "Which doctor are you scheduled to see today?"
        
        patient_name = self.slots['patient_name']
        doctor_name = self.slots['doctor_name']
        
        # Get display version for the response
        if isinstance(doctor_name, dict):
            display_name = doctor_name.get('full_name', str(doctor_name))
        else:
            display_name = doctor_name
        
        # Store patient name in context for persistence across interactions
        self.context.slot_values['patient_name'] = patient_name
        
        # Check appointment database
        appointment = self.verify_appointment(patient_name, doctor_name)
        
        if appointment:
            self.appointment_found = True
            self.state = 'post_checkin'
            # VIDEO SEGMENTS: C5 + DOCTOR AUDIO + C6 + TIME AUDIO + C7
            return f"Perfect! I've confirmed your appointment with {display_name} at {appointment['time']}. Please have a seat in the waiting area. The doctor will be with you shortly."
        else:
            self.state = 'confirm_no_appointment'
            # VIDEO SEGMENTS: C8 + DOCTOR AUDIO + C9
            return f"I don't see an appointment for {patient_name} with {display_name} today. Are you sure you have an appointment scheduled for today?"
    
    def _handle_unknown_doctor(self, doctor_input):
        """Handle case when doctor is not found"""
        suggested_doctors = self.doctor_db.get_all_doctors()
        # VIDEO SEGMENT D1
        return f"I'm sorry, I couldn't find a doctor with that name. Our doctors include: {', '.join(suggested_doctors)}. Which one are you here to see?"
        
    def _is_nonsense_input(self, text):
        """Check if input appears to be nonsense"""
        # Very short input
        if len(text) < 3:
            return True
            
        # Random characters or numbers only
        if re.match(r'^[0-9]+$', text) or re.match(r'^[a-z]{1,3}$', text):
            return True
            
        return False
        
    def get_response(self):
        """Get response based on current state"""
        if self.state == 'ask_name':
            # VIDEO SEGMENT C3
            return "What's your name, please?"
        elif self.state == 'ask_doctor':
            # VIDEO SEGMENT C1
            return "Which doctor are you scheduled to see today?"
        elif self.state == 'post_checkin':
            # VIDEO SEGMENT C7
            return "You're all checked in. Please have a seat in the waiting area."
        elif self.state == 'confirm_no_appointment':
            # Similar to C8 + DOCTOR + C9
            return "I don't see your appointment in our system. Would you like to speak with the receptionist?"
        elif self.state == 'complete':
            if self.appointment_found:
                # VIDEO SEGMENT C7
                return "You're all checked in. Please have a seat in the waiting area."
            else:
                # VIDEO SEGMENT C10
                return "Please speak with our receptionist to resolve any appointment issues."