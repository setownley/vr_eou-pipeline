# utils/name_matching.py
def levenshtein_distance(s1, s2):
    """Calculate the Levenshtein distance between two strings"""
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
        
    if len(s2) == 0:
        return len(s1)
        
    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
        
    return previous_row[-1]

def normalize_name(name):
    """Normalize name for comparison"""
    return name.lower().strip()

def name_similarity(name1, name2):
    """Calculate similarity between two names (0-1)"""
    name1 = normalize_name(name1)
    name2 = normalize_name(name2)
    
    # Perfect match
    if name1 == name2:
        return 1.0
        
    # Calculate Levenshtein distance
    max_len = max(len(name1), len(name2))
    if max_len == 0:
        return 1.0
        
    distance = levenshtein_distance(name1, name2)
    similarity = 1.0 - (distance / max_len)
    
    return similarity

def fuzzy_match(name, candidates, threshold=0.8):
    """Find best fuzzy match from candidates"""
    name = normalize_name(name)
    best_match = None
    best_score = 0
    
    for candidate in candidates:
        score = name_similarity(name, candidate)
        if score > best_score and score >= threshold:
            best_score = score
            best_match = candidate
            
    return best_match