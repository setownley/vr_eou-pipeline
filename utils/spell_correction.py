# utils/spell_correction.py
def get_medical_corrections():
    """Get common medical term corrections"""
    return {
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

def correct_spelling(text):
    """Basic spell correction for common medical terms"""
    corrections = get_medical_corrections()
    
    words = text.split()
    for i, word in enumerate(words):
        if word.lower() in corrections:
            words[i] = corrections[word.lower()]
            
    return ' '.join(words)