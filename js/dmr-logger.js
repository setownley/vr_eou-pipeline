/**
 * js/dmr-logger.js - Logging system for DMR
 * 
 * Provides logging to both console and localStorage
 */
class DMRLogger {
    /**
     * Create a new logger
     * @param {Object} options - Logger options
     * @param {boolean} options.consoleLog - Whether to log to console
     * @param {boolean} options.localStorageLog - Whether to log to localStorage
     * @param {string} options.logKey - Key to use for localStorage
     * @param {HTMLElement} options.debugPanel - Debug panel element (optional)
     * @param {number} options.maxLogSize - Maximum log size in bytes
     */
    constructor(options = {}) {
        // Store options with defaults
        this.options = {
            consoleLog: options.consoleLog !== undefined ? options.consoleLog : true,
            localStorageLog: options.localStorageLog !== undefined ? options.localStorageLog : true,
            logKey: options.logKey || 'dmrLog',
            debugPanel: options.debugPanel || null,
            maxLogSize: options.maxLogSize || 1024 * 1024 // 1MB default
        };
        
        // Store original console methods
        this.originalConsole = {
            log: console.log,
            error: console.error,
            warn: console.warn,
            info: console.info
        };
        
        // Create log storage
        this.logBuffer = '';
        this.lastStorageSave = Date.now();
        this.saveInterval = 1000; // Save every second
        
        // Initialize logging
        this.setupConsoleOverrides();
        
        // Log initialization
        this.log('DMRLogger initialized', 'info');
        
        // Set up automatic saving
        setInterval(() => this.saveLogToStorage(), this.saveInterval);
    }
    
    /**
     * Set up console method overrides
     */
    setupConsoleOverrides() {
        // Override console.log
        console.log = (...args) => {
            this.originalConsole.log.apply(console, args);
            this.log(args, 'log');
        };
        
        // Override console.error
        console.error = (...args) => {
            this.originalConsole.error.apply(console, args);
            this.log(args, 'error');
        };
        
        // Override console.warn
        console.warn = (...args) => {
            this.originalConsole.warn.apply(console, args);
            this.log(args, 'warn');
        };
        
        // Override console.info
        console.info = (...args) => {
            this.originalConsole.info.apply(console, args);
            this.log(args, 'info');
        };
    }
    
    /**
     * Log a message
     * @param {*} args - Log arguments
     * @param {string} level - Log level (log, error, warn, info)
     */
    log(args, level = 'log') {
        // Convert args to string
        const message = Array.isArray(args) ? 
            args.map(arg => 
                typeof arg === 'object' ? JSON.stringify(arg) : String(arg)
            ).join(' ') : 
            String(args);
        
        // Create log entry
        const timestamp = new Date().toISOString();
        const logEntry = `[${timestamp}] [${level.toUpperCase()}] ${message}\n`;
        
        // Add to log buffer
        this.logBuffer += logEntry;
        
        // Add to debug panel if available
        if (this.options.debugPanel) {
            const logLine = document.createElement('div');
            logLine.textContent = `[${level.toUpperCase()}] ${message}`;
            
            // Style based on level
            switch (level) {
                case 'error':
                    logLine.style.color = '#ff5555';
                    break;
                case 'warn':
                    logLine.style.color = '#ffaa55';
                    break;
                case 'info':
                    logLine.style.color = '#55aaff';
                    break;
            }
            
            // Add to debug panel
            this.options.debugPanel.appendChild(logLine);
            this.options.debugPanel.scrollTop = this.options.debugPanel.scrollHeight;
        }
        
        // Save to storage periodically
        if (this.options.localStorageLog && Date.now() - this.lastStorageSave > this.saveInterval) {
            this.saveLogToStorage();
        }
    }
    
    /**
     * Save logs to localStorage
     */
    saveLogToStorage() {
        if (!this.options.localStorageLog || this.logBuffer.length === 0) {
            return;
        }
        
        try {
            // Get existing log
            let existingLog = localStorage.getItem(this.options.logKey) || '';
            
            // Check if log size is too large and trim if needed
            if ((existingLog.length + this.logBuffer.length) > this.options.maxLogSize) {
                // Trim the oldest logs to make space
                const excessSize = (existingLog.length + this.logBuffer.length) - this.options.maxLogSize;
                existingLog = existingLog.substring(excessSize);
                
                // Find the next line break to ensure we start at a clean line
                const firstLineBreak = existingLog.indexOf('\n');
                if (firstLineBreak !== -1) {
                    existingLog = existingLog.substring(firstLineBreak + 1);
                }
                
                // Log warning about trimming
                this.originalConsole.warn(`Log size exceeded ${this.options.maxLogSize} bytes. Oldest logs trimmed.`);
            }
            
            // Append new logs
            const newLog = existingLog + this.logBuffer;
            
            // Save to localStorage
            localStorage.setItem(this.options.logKey, newLog);
            
            // Clear buffer after saving
            this.logBuffer = '';
            this.lastStorageSave = Date.now();
        } catch (error) {
            this.originalConsole.error('Error saving log to localStorage:', error);
            
            // If localStorage is full, clear it and try again
            if (error.name === 'QuotaExceededError') {
                this.originalConsole.warn('localStorage quota exceeded. Clearing old logs.');
                localStorage.removeItem(this.options.logKey);
                localStorage.setItem(this.options.logKey, this.logBuffer);
                this.logBuffer = '';
            }
        }
    }
    
    /**
     * Get the complete log
     * @returns {string} The complete log
     */
    getLog() {
        // Save any buffered logs first
        this.saveLogToStorage();
        
        // Return the complete log
        return localStorage.getItem(this.options.logKey) || '';
    }
    
    /**
     * Clear the log
     */
    clear() {
        this.logBuffer = '';
        localStorage.removeItem(this.options.logKey);
        
        if (this.options.debugPanel) {
            this.options.debugPanel.innerHTML = '';
        }
        
        this.log('Log cleared', 'info');
    }
    
    /**
     * Restore original console methods
     */
    restore() {
        console.log = this.originalConsole.log;
        console.error = this.originalConsole.error;
        console.warn = this.originalConsole.warn;
        console.info = this.originalConsole.info;
    }
}