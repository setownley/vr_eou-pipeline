class ConversationContext:
    def __init__(self):
        self.current_turn = 0
        self.history = []
        self.entities = {}
        self.active_intent = None
        self.previous_intent = None
        self.slot_values = {}
        
    def update(self, user_input, intent, entities=None, slots=None):
        """Update context with new information"""
        self.current_turn += 1
        
        # Update intent tracking
        self.previous_intent = self.active_intent
        self.active_intent = intent
        
        # Store this exchange in history
        self.history.append({
            "turn": self.current_turn,
            "user_input": user_input,
            "intent": intent
        })
        
        # Update entities
        if entities:
            self.entities.update(entities)
            
        # Update slot values
        if slots:
            self.slot_values.update(slots)
            
    def get_context_for_classification(self):
        """Get context information for intent classification"""
        return {
            "previous_intent": self.previous_intent,
            "turn": self.current_turn,
            "entities": self.entities
        }
        
    def get_current_state(self):
        """Get the current conversation state"""
        return {
            "active_intent": self.active_intent,
            "previous_intent": self.previous_intent,
            "turn": self.current_turn,
            "entities": self.entities,
            "slots": self.slot_values
        }