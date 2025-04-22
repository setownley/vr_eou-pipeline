# cli_test_driver.py
from intent_classifier import IntentClassifier
from dialog_manager import DialogManager
from fsm_greeting import GreetingFSM
from fsm_checkin import CheckInFSM
from fsm_facilities import FacilitiesFSM
from fsm_information import InformationFSM
from reference_data import DoctorDatabase, AppointmentDatabase
import logging

def setup_logging():
    """Set up logging configuration"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler("digital_receptionist.log"),
            logging.StreamHandler()
        ]
    )

def main():
    # Setup logging
    setup_logging()
    logger = logging.getLogger("cli_driver")
    
    # Load classifier
    logger.info("Loading intent classifier...")
    try:
        classifier = IntentClassifier.load('model.joblib')
    except FileNotFoundError:
        logger.error("Model file not found. Please run train_classifier.py first.")
        print("Error: Model file not found. Please run train_classifier.py first.")
        return
    
    # Setup reference data
    logger.info("Setting up reference data...")
    doctor_db = DoctorDatabase()
    appointment_db = AppointmentDatabase()
    
    # Setup dialog manager
    logger.info("Setting up dialog manager...")
    dialog_manager = DialogManager(classifier, doctor_db, appointment_db)
    dialog_manager.register_fsm('Greeting', GreetingFSM)
    dialog_manager.register_fsm('CheckIn', CheckInFSM)
    dialog_manager.register_fsm('Facilities', FacilitiesFSM)
    dialog_manager.register_fsm('Information', InformationFSM)
    
    print("\n🏥 Digital Receptionist PoC")
    print("Type 'exit' to quit\n")
    
    # Demo mode flag
    demo_mode = False
    
    while True:
        user_input = input("👤 You: ")
        
        # Check for special commands
        if user_input.lower() == 'exit':
            break
        elif user_input.lower() == 'demo on':
            demo_mode = True
            print("🤖 DR: Demo mode activated. Extra information will be shown.")
            continue
        elif user_input.lower() == 'demo off':
            demo_mode = False
            print("🤖 DR: Demo mode deactivated.")
            continue
            
        # Process input
        response = dialog_manager.process(user_input)
        print(f"🤖 DR: {response}")
        
        # Show debug info in developer mode
        if demo_mode:
            intent, confidence, _ = classifier.predict(user_input)
            print(f"[DEBUG] Detected intent: {intent} (confidence: {confidence:.2f})")
            if dialog_manager.active_fsm:
                print(f"[DEBUG] Current FSM: {type(dialog_manager.active_fsm).__name__}")
                print(f"[DEBUG] State: {dialog_manager.active_fsm.state}")
                if hasattr(dialog_manager.active_fsm, 'slots'):
                    print(f"[DEBUG] Filled slots: {dialog_manager.active_fsm.slots}")
            else:
                print("[DEBUG] No active FSM")

if __name__ == "__main__":
    main()