# text_processor.py
import re
import string

def normalize_text(text):
    """Normalize text for processing"""
    # Convert to lowercase
    text = text.lower()
    
    # Remove punctuation except apostrophes
    text = re.sub(r'[^\w\s\']', ' ', text)
    
    # Replace multiple spaces with single space
    text = re.sub(r'\s+', ' ', text)
    
    # Strip leading and trailing whitespace
    text = text.strip()
    
    return text

def capitalize_name(name):
    """Properly capitalize a name"""
    # Handle empty input
    if not name:
        return name
        
    # Split by spaces and capitalize each part
    parts = name.strip().split()
    capitalized_parts = []
    
    for part in parts:
        # Handle hyphenated names
        if '-' in part:
            subparts = part.split('-')
            capitalized_subparts = [p.capitalize() for p in subparts if p]
            capitalized_parts.append('-'.join(capitalized_subparts))
        else:
            # Handle McName and O'Name patterns
            if part.lower().startswith('mc') and len(part) > 2:
                capitalized_parts.append('Mc' + part[2:3].upper() + part[3:].lower())
            elif part.lower().startswith("o'") and len(part) > 2:
                capitalized_parts.append("O'" + part[2:3].upper() + part[3:].lower())
            else:
                capitalized_parts.append(part.capitalize())
                
    return ' '.join(capitalized_parts)

def correct_spelling(text):
    """Basic spell correction for common medical terms"""
    corrections = {
        'appoitment': 'appointment',
        'appointmnt': 'appointment',
        'apointment': 'appointment', 
        'appt': 'appointment',
        'docter': 'doctor',
        'doctir': 'doctor',
        'dr': 'doctor',
        'checkin': 'check in',
        'scedule': 'schedule',
        'shcedule': 'schedule',
        'recption': 'reception',
        'reciept': 'receipt',
        'insurence': 'insurance',
        'insurrance': 'insurance',
        'cardiology': 'cardiology',
        'dermatalogy': 'dermatology',
        'dermotology': 'dermatology',
        'nurology': 'neurology',
        'pedatrics': 'pediatrics',
        'pediatrcs': 'pediatrics'
    }
    
    words = text.split()
    for i, word in enumerate(words):
        if word.lower() in corrections:
            words[i] = corrections[word.lower()]
            
    return ' '.join(words)