# cli_test_driver.py
from intent_classifier import IntentClassifier
from dialog_manager import DialogManager
from fsm_greeting import GreetingFSM
from fsm_checkin import CheckInFSM
from fsm_facilities import FacilitiesFSM
from fsm_information import InformationFSM
from reference_data import DoctorDatabase, AppointmentDatabase
from video_player import VideoPlayer  # Import the VideoPlayer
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
    
    # Initialize video player
    video_player = VideoPlayer(video_dir="videos")
    
    print("\n🏥 Digital Receptionist PoC")
    print("Type 'exit' to quit")
    print("Type 'demo on/off' to toggle debug info")
    print("Type 'vtext on/off' to toggle video segment text display")
    print("Type 'video on/off' to toggle actual video playback\n")
    
    # Mode flags
    demo_mode = False
    vtext_mode = False  # Display video segment IDs but don't play
    video_mode = False  # Actually play the videos
    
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
        elif user_input.lower() == 'vtext on':
            vtext_mode = True
            dialog_manager.set_video_mode(True)
            print("🤖 DR: Video text mode activated. Responses will show video segment IDs.")
            continue
        elif user_input.lower() == 'vtext off':
            vtext_mode = False
            dialog_manager.set_video_mode(False)
            print("🤖 DR: Video text mode deactivated.")
            continue
        elif user_input.lower() == 'video on':
            video_mode = True
            dialog_manager.set_video_mode(True)
            print("🤖 DR: Video playback mode activated. Videos will be played.")
            continue
        elif user_input.lower() == 'video off':
            video_mode = False
            print("🤖 DR: Video playback mode deactivated.")
            continue
            
        # Process input
        response = dialog_manager.process(user_input)
        
        # Extract video segments if this is in the response format "[VIDEO: segments] text"
        video_segments = []
        text_response = response
        
        if isinstance(response, str) and "[VIDEO:" in response:
            # Extract segments from the format "[VIDEO: C1 → C2 → DR3] Text response"
            segments_part = response.split("]")[0].replace("[VIDEO:", "").strip()
            video_segments = [seg.strip() for seg in segments_part.split("→")]
            text_response = response.split("]", 1)[1].strip()
        
        # Display text response
        print(f"🤖 DR: {text_response}")
        
        # Display video segments if in vtext mode (or if playing videos)
        if video_segments and (vtext_mode or video_mode):
            print(f"📹 Video segments: {' → '.join(video_segments)}")
        
        # Actually play videos if in video mode
        if video_segments and video_mode:
            # Check if all segments exist before playing
            missing_segments = []
            for segment in video_segments:
                import os
                if not os.path.exists(os.path.join("videos", f"{segment}.mp4")):
                    missing_segments.append(segment)
                    
            if missing_segments:
                print(f"⚠️ Warning: Missing video segments: {', '.join(missing_segments)}")
            else:
                print("▶️ Playing video sequence...")
                video_player.play_segments(video_segments)
        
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