# train_classifier.py - improved debugging
import yaml
from intent_classifier import IntentClassifier
import random

def train_classifier():
    # Load training data
    print("Loading intents from file...")
    with open('intents.yml', 'r') as f:
        intents_data = yaml.safe_load(f)
    
    print(f"Found {len(intents_data)} intent categories:")
    for intent, examples in intents_data.items():
        print(f"  - {intent}: {len(examples)} examples")
    
    texts = []
    labels = []
    
    # Process training examples
    for intent, examples in intents_data.items():
        for example in examples:
            texts.append(example)
            labels.append(intent)
    
    # Train the classifier
    print(f"\nTraining classifier on {len(texts)} examples...")
    classifier = IntentClassifier(confidence_threshold=0.4)  # Lower the threshold
    classifier.train(texts, labels)
    
    # Test some basic greetings explicitly
    print("\nTesting basic greetings:")
    test_greetings = ["hello", "hi", "good morning", "hey", "hi there"]
    for greeting in test_greetings:
        intent, confidence, _ = classifier.predict(greeting)
        print(f"'{greeting}' -> {intent} (confidence: {confidence:.2f})")
    
    # Save the trained model
    classifier.save('model.joblib')
    print(f"Trained classifier on {len(texts)} examples across {len(set(labels))} intents")
    
    # Quick validation on random samples
    random.seed(42)
    test_samples = random.sample(texts, min(10, len(texts)))
    print("\nValidation on random sample inputs:")
    for sample in test_samples:
        intent, confidence, _ = classifier.predict(sample)
        print(f"'{sample}' -> {intent} (confidence: {confidence:.2f})")

if __name__ == "__main__":
    train_classifier()