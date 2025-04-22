# test_classifier.py
from intent_classifier import IntentClassifier

def test_classifier():
    # Load the trained model
    classifier = IntentClassifier.load('model.joblib')
    
    # Test samples
    test_samples = [
        "hello",
        "hi there",
        "good morning",
        "I'm here for my appointment",
        "I have an appointment with Dr. Johnson",
        "I'm checking in for my visit",
        "hey",
        "is dr. Patel working today?",
        "is my appointment at 3pm?",
    ]
    
    # Run tests
    print("Testing Intent Classifier:")
    print("-" * 40)
    
    for sample in test_samples:
        intent, confidence = classifier.predict(sample)
        print(f"Input: '{sample}'")
        print(f"Predicted Intent: {intent} (confidence: {confidence:.2f})")
        print("-" * 40)

if __name__ == "__main__":
    test_classifier()