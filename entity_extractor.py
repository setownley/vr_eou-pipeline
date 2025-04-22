# entity_extractor.py
import re

def extract_doctor_name(text):
    """Extract potential doctor name from text"""
    # Standard pattern
    doctor_pattern = r'(?:dr\.?|doctor)\s+([a-zA-Z]+)'
    
    # Alternative suggestion patterns
    alt_patterns = [
        r'(?:maybe|perhaps|think|with|see)\s+(?:dr\.?|doctor)\s+([a-zA-Z]+)',
        r'(?:it(?:\s+was)?\s+(?:with)?\s+(?:dr\.?|doctor)\s+([a-zA-Z]+))'
    ]
    
    # Try standard pattern first
    match = re.search(doctor_pattern, text.lower())
    if match:
        return match.group(1)
    
    # Try alternative patterns
    for pattern in alt_patterns:
        match = re.search(pattern, text.lower())
        if match:
            return match.group(1)
            
    return None

def extract_entities(text):
    """Extract entities from user input"""
    entities = {}
    
    # Extract doctor name
    doctor_name = extract_doctor_name(text)
    if doctor_name:
        entities['doctor_name'] = doctor_name
        
    # Print extraction results for debugging
    print(f"Extracted entities from '{text}': {entities}")
    
    return entities