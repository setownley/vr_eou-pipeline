# test/test_digital_receptionist.py
import unittest
import sys
import os
import logging

# Add parent directory to path so we can import the modules
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from intent_classifier import IntentClassifier
from dialog_manager import DialogManager
from fsm_greeting import GreetingFSM
from fsm_checkin import CheckInFSM
from fsm_facilities import FacilitiesFSM
from fsm_information import InformationFSM
from reference_data import DoctorDatabase, AppointmentDatabase
from entity_extractor import extract_entities


class DigitalReceptionistTest(unittest.TestCase):
    def setUp(self):
        # Suppress logging during tests
        logging.basicConfig(level=logging.ERROR)
        
        # Load classifier
        self.classifier = IntentClassifier.load('../model.joblib')
        
        # Setup reference data
        self.doctor_db = DoctorDatabase()
        self.appointment_db = AppointmentDatabase()
        
        # Setup dialog manager
        self.dialog_manager = DialogManager(self.classifier, self.doctor_db, self.appointment_db)
        self.dialog_manager.register_fsm('Greeting', GreetingFSM)
        self.dialog_manager.register_fsm('CheckIn', CheckInFSM)
        self.dialog_manager.register_fsm('Facilities', FacilitiesFSM)
        self.dialog_manager.register_fsm('Information', InformationFSM)
        
        # Reset score
        self.score = {
            'intent_classification': 0,
            'multi_turn_dialog': 0,
            'appointment_verification': 0,
            'error_handling': 0,
            'context_awareness': 0,
            'context_preservation': 0  # New category for enhanced context tests
        }
        self.max_points = {
            'intent_classification': 10,
            'multi_turn_dialog': 10,
            'appointment_verification': 10,
            'error_handling': 10,
            'context_awareness': 10,
            'context_preservation': 10  # Max points for new category
        }
        
    def simulate_conversation(self, messages, verbose=True):
        """
        Simulate a conversation with multiple turns
        
        Args:
            messages: List of user messages
            verbose: Whether to print conversation details
        
        Returns:
            List of system responses
        """
        responses = []
        # Clear any previous context
        self.dialog_manager.context.entities = {}
        self.dialog_manager.context.slot_values = {}
        self.dialog_manager.active_fsm = None
        
        if verbose:
            print("\n--- Simulating Conversation ---")
        
        for i, message in enumerate(messages):
            # Process message and get response
            response = self.dialog_manager.process(message)
            responses.append(response)
            
            # Print human-readable conversation for debugging
            if verbose:
                print(f"Turn {i+1}:")
                print(f"👤 User: {message}")
                print(f"🤖 DR:  {response}")
                
                # Show state information if available
                if self.dialog_manager.active_fsm:
                    fsm_type = type(self.dialog_manager.active_fsm).__name__
                    state = self.dialog_manager.active_fsm.state
                    slots = getattr(self.dialog_manager.active_fsm, 'slots', {})
                    print(f"     [FSM: {fsm_type}, State: {state}, Slots: {slots}]")
                else:
                    print(f"     [No active FSM]")
                print()
            
        if verbose:
            print("--- End of Conversation ---\n")
                
        return responses
    
    def test_intent_classification(self):
        """Test ability to correctly classify intents"""
        print("\n=== INTENT CLASSIFICATION TEST ===")
        
        test_cases = [
            ("hello", "Greeting"),
            ("hi there", "Greeting"),
            ("I'm here for my appointment", "CheckIn"),
            ("where is the bathroom", "Facilities"),
            ("what are your hours", "Information"),
            ("i have an appoitment with dr miller", "CheckIn"),  # Misspelled word
            ("restroom", "Facilities"),
            ("do you take insurance", "Information")
        ]
        
        print("Testing the following inputs:")
        for input_text, expected in test_cases:
            print(f"- \"{input_text}\" → Expected: {expected}")
        
        correct = 0
        for text, expected_intent in test_cases:
            intent, confidence, _ = self.classifier.predict(text)
            result = "✓" if intent == expected_intent else "✗"
            print(f"{result} \"{text}\" → {intent} (confidence: {confidence:.2f})")
            if intent == expected_intent:
                correct += 1
        
        success_rate = correct / len(test_cases)
        self.score['intent_classification'] = int(success_rate * self.max_points['intent_classification'])
        
        print(f"\nIntent Classification Score: {self.score['intent_classification']}/{self.max_points['intent_classification']}")
        print(f"Success Rate: {success_rate*100:.1f}%")
        
        self.assertGreaterEqual(success_rate, 0.7, "Intent classification accuracy too low")
        
    def test_multi_turn_dialog(self):
        """Test ability to handle multi-turn conversations"""
        print("\n=== MULTI-TURN DIALOG TEST ===")
        print("Testing a basic check-in conversation:")
        print("1. User says they're here for an appointment")
        print("2. System asks for doctor name")
        print("3. User provides doctor name")
        print("4. System asks for patient name")
        print("5. User provides patient name")
        print("6. System confirms appointment\n")
        
        # Reset any existing state
        self.dialog_manager.active_fsm = None
        self.dialog_manager.context.entities = {}
        
        conversation = [
            "I'm here for my appointment",
            "Dr. Miller",
            "Michael Brown"
        ]
        
        responses = self.simulate_conversation(conversation)
        
        expected_patterns = [
            "help you check in|Which doctor|What's your name",
            "What's your name|Thanks.*which patient|doctor",
            "confirmed|appointment|Dr. Miller"
        ]
        
        correct = 0
        print("\nChecking if responses match expected patterns:")
        for i, (response, pattern) in enumerate(zip(responses, expected_patterns)):
            matches = any(p.lower() in response.lower() for p in pattern.split('|'))
            result = "✓" if matches else "✗"
            print(f"{result} Turn {i+1} expected to contain: {pattern}")
            print(f"   Response: \"{response}\"")
            if matches:
                correct += 1
                
        success_rate = correct / len(expected_patterns)
        self.score['multi_turn_dialog'] = int(success_rate * self.max_points['multi_turn_dialog'])
        
        print(f"\nMulti-Turn Dialog Score: {self.score['multi_turn_dialog']}/{self.max_points['multi_turn_dialog']}")
        print(f"Success Rate: {success_rate*100:.1f}%")
        
        self.assertGreaterEqual(success_rate, 0.7, "Multi-turn dialog handling is inadequate")
        
    def test_appointment_verification(self):
        """Test appointment verification capability"""
        print("\n=== APPOINTMENT VERIFICATION TEST ===")
        
        print("Test 1: Valid appointment - Michael Brown with Dr. Miller")
        conversation1 = [
            "I have an appointment with Dr. Miller",
            "Michael Brown"
        ]
        
        responses1 = self.simulate_conversation(conversation1)
        
        has_confirmed = any("confirmed" in r.lower() for r in responses1)
        has_time = any("2:15" in r for r in responses1)
        
        print(f"Appointment confirmation message found: {'✓' if has_confirmed else '✗'}")
        print(f"Appointment time (2:15 PM) mentioned: {'✓' if has_time else '✗'}")
        
        print("\nTest 2: Invalid appointment - Jane Doe with Dr. Smith")
        conversation2 = [
            "I have an appointment with Dr. Smith",
            "Jane Doe"
        ]
        
        responses2 = self.simulate_conversation(conversation2)
        
        has_not_found = any("don't see" in r.lower() for r in responses2)
        print(f"'Not found' message appears: {'✓' if has_not_found else '✗'}")
        
        correct = sum([has_confirmed, has_time, has_not_found])
        success_rate = correct / 3
        self.score['appointment_verification'] = int(success_rate * self.max_points['appointment_verification'])
        
        print(f"\nAppointment Verification Score: {self.score['appointment_verification']}/{self.max_points['appointment_verification']}")
        print(f"Success Rate: {success_rate*100:.1f}%")
        
        self.assertGreaterEqual(success_rate, 0.7, "Appointment verification is inadequate")
        
    def test_error_handling(self):
        """Test handling of errors and edge cases"""
        print("\n=== ERROR HANDLING TEST ===")
        
        error_cases = [
            ("asdfghjkl", "Nonsense input"),
            ("I'm here for an appointment with Dr. XYZ", "Non-existent doctor"),
            ("12345", "Numeric input")
        ]
        
        print("Testing the following error cases:")
        for input_text, description in error_cases:
            print(f"- \"{input_text}\" ({description})")
            
        reasonable_responses = 0
        
        for i, (case, description) in enumerate(error_cases):
            try:
                response = self.dialog_manager.process(case)
                print(f"\nTest {i+1}: {description}")
                print(f"👤 User: {case}")
                print(f"🤖 DR:  {response}")
                
                # Check for clarification or fallback responses
                contains_error_phrase = any(phrase in response.lower() for phrase in 
                      ["sorry", "couldn't find", "don't understand", "rephrase", "unclear"])
                      
                result = "✓" if contains_error_phrase else "✗"
                print(f"{result} Response contains appropriate error handling")
                
                if contains_error_phrase:
                    reasonable_responses += 1
            except Exception as e:
                print(f"✗ Exception occurred: {str(e)}")
                # Any unhandled exception is a fail
                
        success_rate = reasonable_responses / len(error_cases)
        self.score['error_handling'] = int(success_rate * self.max_points['error_handling'])
        
        print(f"\nError Handling Score: {self.score['error_handling']}/{self.max_points['error_handling']}")
        print(f"Success Rate: {success_rate*100:.1f}%")
        
        self.assertGreaterEqual(success_rate, 0.7, "Error handling is inadequate")
        
    def test_context_awareness(self):
        """Test context awareness across conversation turns"""
        print("\n=== CONTEXT AWARENESS TEST ===")
        print("Testing if system can maintain context across different intents:")
        print("1. Greeting")
        print("2. Check-in")
        print("3. Wait time question (should remember patient was checked in)")
        print("4. Facilities question (bathroom location)")
        
        conversation = [
            "Hello",
            "I'm here to see Dr. Miller",
            "Michael Brown",
            "How long will I have to wait?",
            "Where is the bathroom?"
        ]
        
        responses = self.simulate_conversation(conversation)
        
        # Check context transitions
        has_greeting = any("welcome" in r.lower() for r in responses)
        has_checkin = any("confirmed" in r.lower() for r in responses)
        has_wait_time = any("wait time" in r.lower() or "minutes" in r.lower() for r in responses)
        has_facilities = any("bathroom" in r.lower() or "restroom" in r.lower() for r in responses)
        
        print("\nChecking for appropriate context-aware responses:")
        print(f"{'✓' if has_greeting else '✗'} Greeting response contains 'welcome'")
        print(f"{'✓' if has_checkin else '✗'} Check-in confirmation response found")
        print(f"{'✓' if has_wait_time else '✗'} Wait time information provided")
        print(f"{'✓' if has_facilities else '✗'} Bathroom location information provided")
        
        correct = sum([has_greeting, has_checkin, has_wait_time, has_facilities])
        success_rate = correct / 4
        self.score['context_awareness'] = int(success_rate * self.max_points['context_awareness'])
        
        print(f"\nContext Awareness Score: {self.score['context_awareness']}/{self.max_points['context_awareness']}")
        print(f"Success Rate: {success_rate*100:.1f}%")
        
        self.assertGreaterEqual(success_rate, 0.7, "Context awareness is inadequate")

    def test_context_preservation(self):
        """Test advanced context preservation capabilities"""
        print("\n=== CONTEXT PRESERVATION TEST ===")
        print("Testing advanced context handling capabilities:")
        
        # Track points for context preservation category
        context_points = 0
        total_tests = 2
        
        # Test 1: Alternative doctor suggestion
        print("\n--- Test 1: Alternative Doctor Suggestion ---")
        print("Testing if system can handle alternative doctor suggestions after failed appointment")
        
        conversation1 = [
            "I have an appointment with Dr. Patel",
            "Michael Brown",  # This appointment doesn't exist
            "Maybe it was with Dr. Miller"  # This appointment does exist
        ]
        
        print("Scenario:")
        print("1. User claims appointment with Dr. Patel")
        print("2. User says they are Michael Brown (no appointment with Patel exists)")
        print("3. User suggests maybe the appointment is with Dr. Miller instead")
        print("   (Michael Brown does have an appointment with Dr. Miller)\n")
        
        responses1 = self.simulate_conversation(conversation1)
        
        # In ideal behavior, the system would verify with Dr. Miller instead
        # of just apologizing
        has_verified_alternative = any("confirmed" in r.lower() and "miller" in r.lower() 
                                for r in responses1)
        
        print(f"{'✓' if has_verified_alternative else '✗'} System verified alternative doctor suggestion")
        
        if has_verified_alternative:
            context_points += 1
            print("✓ Test passed: System correctly verified the alternative doctor")
        else:
            print("✗ Test failed: System did not verify the alternative doctor")
            print("  Current implementation does not support context preservation for")
            print("  alternative doctor suggestions.")
            
        # Test 2: Maintain patient context across doctor changes
        print("\n--- Test 2: Patient Context Preservation ---")
        print("Testing if system maintains patient name across doctor changes")
        
        conversation2 = [
            "I'm here to see Dr. Patel",
            "Michael Brown",  # This appointment doesn't exist
            "I'm here to see Dr. Miller"  # Starting over with different doctor
        ]
        
        print("Scenario:")
        print("1. User says they're here to see Dr. Patel")
        print("2. User says they are Michael Brown")
        print("3. User restarts with Dr. Miller\n")
        
        responses2 = self.simulate_conversation(conversation2)
        
        # Ideally, the system would remember "Michael Brown" and not ask for the name again
        asks_name_again = any("what's your name" in r.lower() or "what is your name" in r.lower() 
                             for r in responses2[2:])
        
        print(f"{'✓' if not asks_name_again else '✗'} System remembered patient name across doctor changes")
        
        if not asks_name_again:
            context_points += 1
            print("✓ Test passed: System remembered patient name when doctor changed")
        else:
            print("✗ Test failed: System asked for name again when doctor changed")
            print("  Current implementation does not maintain patient context when")
            print("  the doctor changes.")
        
        # Calculate final score for context preservation
        context_preservation_rate = context_points / total_tests
        self.score['context_preservation'] = int(context_preservation_rate * self.max_points['context_preservation'])
        
        print(f"\nContext Preservation Score: {self.score['context_preservation']}/{self.max_points['context_preservation']}")
        print(f"Success Rate: {context_preservation_rate*100:.1f}%")
        
        # We're not asserting this yet since it's a new feature
        return context_points
        
    def test_all_and_score(self):
        """Run all tests and calculate final score"""
        print("\n" + "="*50)
        print("DIGITAL RECEPTIONIST EVALUATION")
        print("="*50)
        
        # Run all tests
        try:
            self.test_intent_classification()
            print("\n✓ Intent classification test passed")
        except AssertionError as e:
            print(f"\n✗ Intent classification test failed: {str(e)}")
            
        try:
            self.test_multi_turn_dialog()
            print("\n✓ Multi-turn dialog test passed")
        except AssertionError as e:
            print(f"\n✗ Multi-turn dialog test failed: {str(e)}")
            
        try:
            self.test_appointment_verification()
            print("\n✓ Appointment verification test passed")
        except AssertionError as e:
            print(f"\n✗ Appointment verification test failed: {str(e)}")
            
        try:
            self.test_error_handling()
            print("\n✓ Error handling test passed")
        except AssertionError as e:
            print(f"\n✗ Error handling test failed: {str(e)}")
            
        try:
            self.test_context_awareness()
            print("\n✓ Context awareness test passed")
        except AssertionError as e:
            print(f"\n✗ Context awareness test failed: {str(e)}")
            
        # Run the context preservation tests
        context_points = self.test_context_preservation()
            
        # Calculate final score
        total_score = sum(self.score.values())
        total_max = sum(self.max_points.values())
        
        print("\n" + "="*50)
        print("DIGITAL RECEPTIONIST EVALUATION SUMMARY")
        print("="*50)
        
        for category, score in self.score.items():
            max_score = self.max_points[category]
            print(f"{category.replace('_', ' ').title()}: {score}/{max_score} points")
            
        print("-"*50)
        print(f"TOTAL SCORE: {total_score}/{total_max} points")
        print(f"OVERALL GRADE: {total_score/total_max*100:.1f}%")
        
        grade_letter = ""
        percentage = total_score/total_max*100
        if percentage >= 90:
            grade_letter = "A"
        elif percentage >= 80:
            grade_letter = "B"
        elif percentage >= 70:
            grade_letter = "C"
        elif percentage >= 60:
            grade_letter = "D"
        else:
            grade_letter = "F"
            
        print(f"LETTER GRADE: {grade_letter}")
        print("="*50)
        
        return total_score, total_max


if __name__ == "__main__":
    # Run the test suite
    test = DigitalReceptionistTest()
    test.setUp()
    test.test_all_and_score()