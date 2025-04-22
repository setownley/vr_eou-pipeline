# utils/logger.py
import logging

def setup_logger(name, level=logging.INFO):
    """Set up a logger with the given name and level"""
    logger = logging.getLogger(name)
    
    # Check if logger already has handlers to avoid duplicates
    if not logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
    logger.setLevel(level)
    return logger