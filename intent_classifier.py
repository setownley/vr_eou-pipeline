# intent_classifier.py - improved for better classification
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from text_processor import normalize_text, correct_spelling
import joblib
import numpy as np

class IntentClassifier:
    def __init__(self, confidence_threshold=0.3):  # Lower threshold
        self.pipeline = Pipeline([
            ('tfidf', TfidfVectorizer(
                ngram_range=(1, 2),  # Reduce n-gram range
                max_features=1000,   # Reduce features to avoid overfitting
                min_df=1,            # Include rare terms
                max_df=0.9
            )),
            ('clf', LogisticRegression(
                solver='liblinear',
                C=10.0,              # Increase regularization parameter
                class_weight='balanced'
            ))
        ])
        self.labels = []
        self.confidence_threshold = confidence_threshold
        
    def preprocess(self, texts):
        """Preprocess text data for classification"""
        return [normalize_text(text) for text in texts]
        
    def train(self, texts, labels):
        """Train the classifier with preprocessed texts"""
        processed_texts = self.preprocess(texts)
        self.labels = list(set(labels))
        self.pipeline.fit(processed_texts, labels)
        
    def predict(self, text, context=None):
        """Predict intent with confidence score, considering context"""
        # Apply spell correction
        text = correct_spelling(text)
        processed_text = normalize_text(text)
        
        # Handle very short inputs directly for common cases
        if processed_text in ["hi", "hello", "hey"]:
            return "Greeting", 0.95, {"Greeting": 0.95}
        
        # Get raw prediction and confidence
        intent = self.pipeline.predict([processed_text])[0]
        probas = self.pipeline.predict_proba([processed_text])[0]
        confidence = max(probas)
        
        # Apply context weighting if available
        if context and 'previous_intent' in context:
            # Boost confidence for follow-up intents
            if context['previous_intent'] == 'CheckIn' and intent == 'Information':
                confidence *= 1.2
                
        # Check confidence threshold
        if confidence < self.confidence_threshold:
            return "Unclear", confidence, dict(zip(self.labels, probas))
            
        return intent, confidence, dict(zip(self.labels, probas))
        
    def save(self, path):
        """Save the classifier to a file"""
        joblib.dump(self, path)
        
    @classmethod
    def load(cls, path):
        """Load a classifier from a file"""
        return joblib.load(path)