# dialog_manager.py
from conversation_context import ConversationContext
from entity_extractor import extract_entities
from text_processor import normalize_text, correct_spelling
import logging
import re

class DialogManager:
    def __init__(self, intent_classifier, doctor_db, appointment_db, video_mode=False):
        self.classifier = intent_classifier
        self.doctor_db = doctor_db
        self.appointment_db = appointment_db
        self.active_fsm = None
        self.fsm_registry = {}
        self.context = ConversationContext()
        self.video_mode = video_mode  # Flag to enable/disable video output
        
        # Set up logging
        self.logger = logging.getLogger("dialog_manager")
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        self.logger.addHandler(handler)
        self.logger.setLevel(logging.INFO)
        
    def register_fsm(self, intent, fsm_class):
        """Register an FSM class to handle a specific intent"""
        self.fsm_registry[intent] = fsm_class
        
    def process(self, text):
        """Process user input and return appropriate response"""
        original_text = text
        # Apply spell correction
        text = correct_spelling(text)
        normalized_text = normalize_text(text)
        
        # Extract potential entities
        entities = extract_entities(normalized_text)
        
        # Update context with extracted entities
        if entities:
            self.context.entities.update(entities)
        
        # Check for nonsense input
        if self._is_nonsense_input(normalized_text):
            response = {
                "text": "I'm sorry, I didn't understand that. Could you please rephrase your question or request?",
                "video_segments": ["E1"]
            }
            return self._format_output(response)
            
        # Check for unknown doctor names
        if 'doctor_name' in entities:
            doctor = self.doctor_db.get_doctor(entities['doctor_name'])
            if not doctor and (re.search(r'dr\.?\s+\w+', normalized_text.lower()) or 
                              'appointment' in normalized_text.lower()):
                response = {
                    "text": "I'm sorry, I couldn't find that doctor in our system. Our doctors include: " + 
                           ", ".join(self.doctor_db.get_all_doctors()) + ". Please try again with one of these doctors.",
                    "video_segments": ["D1"]
                }
                return self._format_output(response)
        
        # If we have an active FSM, continue with it
        if self.active_fsm and not self.active_fsm.is_complete():
            # Check for interruption with high confidence
            intent, confidence, all_intents = self.classifier.predict(
                normalized_text, self.context.get_context_for_classification()
            )
            
            self.logger.info(f"Active FSM: {type(self.active_fsm).__name__}, " 
                            f"Intent: {intent}, Confidence: {confidence:.2f}")
            
            # Special handling for alternative doctor suggestions in confirm_no_appointment state
            if (hasattr(self.active_fsm, 'state') and 
                self.active_fsm.state == 'confirm_no_appointment' and
                'doctor_name' in entities):
                
                doctor = self.doctor_db.get_doctor(entities['doctor_name'])
                if doctor:
                    self.active_fsm.slots['doctor_name'] = doctor
                    # At this point we want to recheck with new doctor
                    return self._format_output(self.active_fsm.verify_and_complete())
            
            # Allow interruption for high-confidence intents except Unclear
            if (confidence > 0.8 and intent != "Unclear" and 
                    intent != self.context.active_intent):
                self.logger.info(f"Interrupting current flow with {intent}")
                # Store current FSM state if we want to resume later
                prev_fsm = self.active_fsm
                
                # Start new flow
                if intent in self.fsm_registry:
                    self.active_fsm = self.fsm_registry[intent](
                        self.context, self.doctor_db, self.appointment_db
                    )
                    self.context.update(original_text, intent, entities)
                    return self._format_output(self.active_fsm.handle_intent(intent, normalized_text))
            
            # Continue with current FSM
            response = self.active_fsm.resume(normalized_text)
            
            # Update slots in context from FSM
            if hasattr(self.active_fsm, 'slots'):
                self.context.slot_values.update(self.active_fsm.slots)
                
            # Clear FSM if complete
            if self.active_fsm.is_complete():
                self.active_fsm = None
                
            return self._format_output(response)
            
        # No active FSM, classify intent and start new flow
        intent, confidence, all_intents = self.classifier.predict(
            normalized_text, self.context.get_context_for_classification()
        )
        
        self.logger.info(f"New intent: {intent}, Confidence: {confidence:.2f}")
        self.logger.debug(f"All intents: {all_intents}")
        
        # Update context with new intent and entities
        self.context.update(original_text, intent, entities)
        
        # Handle unclear intent
        if intent == "Unclear":
            return self._format_output(self.handle_unclear_intent(normalized_text, all_intents))
            
        # Clear doctor entity when starting new check-in flow
        if intent == "CheckIn":
            # Reset doctor info for new check-in but only if not in current input
            if 'doctor_name' in self.context.entities and 'doctor_name' not in entities:
                del self.context.entities['doctor_name']
        
        # Start appropriate FSM for the intent
        if intent in self.fsm_registry:
            self.active_fsm = self.fsm_registry[intent](
                self.context, self.doctor_db, self.appointment_db
            )
            
            # If we have a patient name from previous interaction, preserve it
            if 'patient_name' in self.context.slot_values:
                self.active_fsm.slots['patient_name'] = self.context.slot_values['patient_name']
                
            return self._format_output(self.active_fsm.handle_intent(intent, normalized_text))
            
        # Fallback for unregistered intents
        response = {
            "text": "I'm sorry, I'm not able to help with that right now. How else can I assist you today?",
            "video_segments": ["E5"]
        }
        return self._format_output(response)
        
    def handle_unclear_intent(self, text, all_intents):
        """Handle cases where intent is unclear"""
        # Find the top two intents
        sorted_intents = sorted(
            all_intents.items(), 
            key=lambda x: x[1], 
            reverse=True
        )
        
        if len(sorted_intents) >= 2:
            top_intent, top_conf = sorted_intents[0]
            second_intent, second_conf = sorted_intents[1]
            
            # If they're close, ask for clarification
            if top_conf - second_conf < 0.2:
                if top_intent == "CheckIn" and second_intent == "Information":
                    return {
                        "text": "Are you here for an appointment, or did you need information about our services?",
                        "video_segments": ["E2"]
                    }
                elif top_intent == "Greeting" and second_intent == "CheckIn":
                    return {
                        "text": "Hello! Are you here for an appointment today?",
                        "video_segments": ["E3"]
                    }
                    
        # Generic clarification
        return {
            "text": "I'm not sure I understood. Could you please rephrase that?",
            "video_segments": ["E4"]
        }
        
    def _is_nonsense_input(self, text):
        """Check if input appears to be nonsense"""
        # Very short input with no clear meaning
        if len(text) < 3:
            return True
            
        # Random characters or numbers only
        if re.match(r'^[0-9]+$', text) or re.match(r'^[a-z]{1,3}$', text):
            return True
            
        # Gibberish detection - high consonant to vowel ratio
        consonants = sum(1 for c in text if c.lower() in 'bcdfghjklmnpqrstvwxyz')
        vowels = sum(1 for c in text if c.lower() in 'aeiou')
        if vowels > 0 and consonants / vowels > 5:  # More than 5 consonants per vowel
            return True
            
        return False
    
    def _format_output(self, response):
        """Format the response based on video mode setting"""
        # Handle both dictionary and string responses
        if isinstance(response, str):
            text = response
            video_segments = []
        else:
            text = response.get("text", "")
            video_segments = response.get("video_segments", [])
        
        # In video mode, format response to show video segments
        if self.video_mode and video_segments:
            segments_str = " → ".join(video_segments)
            return f"[VIDEO: {segments_str}] {text}"
        else:
            return text
            
    def set_video_mode(self, enabled):
        """Enable or disable video mode"""
        self.video_mode = enabled