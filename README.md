# Digital Receptionist PoC

A console-based proof of concept for a medical clinic digital receptionist system.

## Overview

This PoC implements a simple conversational system capable of:
- Greeting patients
- Checking in patients for appointments

The system uses:
- Scikit-learn for intent classification
- Finite State Machines (FSMs) for dialog management
- A simple console interface for interaction

## Setup

1. Create a virtual environment:
   ```
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

2. Install dependencies:
   ```
   pip install -r requirements.txt
   ```

3. Train the intent classifier:
   ```
   python train_classifier.py
   ```

## Usage

Run the CLI test driver:
```
python cli_test_driver.py
```

## Sample Conversations

### Greeting Flow
```
👤 You: hi there
🤖 DR: Hello! Welcome to our clinic. How can I help you today?
```

### Check-In Flow
```
👤 You: I'm here for my appointment
🤖 DR: Great! I'll help you check in. What's your name?

👤 You: John Smith
🤖 DR: Thanks, John Smith. Which doctor are you scheduled to see today?

👤 You: Dr. Miller
🤖 DR: Perfect! I've confirmed your appointment with Dr. Miller. Please have a seat in the waiting area. The doctor will be with you shortly.
```

## Project Structure

- `intents.yml`: Training examples for the intent classifier
- `train_classifier.py`: Script to train the intent classifier
- `intent_classifier.py`: Intent classification module
- `fsm_base.py`: Base class for finite state machines
- `fsm_greeting.py`: FSM for greeting patients
- `fsm_checkin.py`: FSM for appointment check-ins
- `dialog_manager.py`: Manages dialog flow and FSM transitions
- `cli_test_driver.py`: Console interface for testing the system

## Next Steps

- Add more intents and dialog flows
- Implement data validation
- Connect to appointment scheduling system
- Add error handling for edge cases