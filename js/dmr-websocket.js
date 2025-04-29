/**
 * js/dmr-websocket.js - WebSocket client for backend communication
 * 
 * WebSocket client for the DMR player
 * Handles communication with the Python backend
 */
class DMRWebSocketClient {
    /**
     * Create a new WebSocket client
     * @param {string} url - WebSocket server URL
     * @param {DMRPlayer} player - Reference to the player instance
     */
    constructor(url, player) {
        console.info(`Creating WebSocket client for ${url}`);
        
        this.url = url;
        this.player = player;
        this.socket = null;
        this.reconnectAttemptCount = 0; // Just for logging purposes
        this.reconnectDelay = 10000; // Fixed 10 second delay
        this.reconnectTimer = null; // Single timer for reconnection
        this.isConnecting = false; // Flag to track connection attempts
        
        // Get the status indicator elements
        this.statusOffline = document.getElementById('status-offline');
        this.statusConnecting = document.getElementById('status-connecting');
        
        // Set player event callback
        this.player.setEventCallback(this.sendEvent.bind(this));
        
        // Start with connecting indicator for initial connection
        this.showConnectingStatus();
        
        // Connect on startup
        this.connect();
        
        // Set a timeout to check if connection was successful
        setTimeout(() => {
            if (!this.socket || this.socket.readyState !== WebSocket.OPEN) {
                console.log('No backend connection after timeout, starting idle loop automatically');
                
                // Show offline indicator after initial connection timeout
                this.showOfflineStatus();
                
                // Initialize the player with the default idle video
                this.player.initialize('./videos/idle.webm', 'auto-init');
                
                // Schedule reconnection
                this.scheduleReconnect();
            }
        }, 3000); // 3 second timeout
    }
    
    /**
     * Connect to the WebSocket server
     */
    connect() {
        // If already connecting, don't try again
        if (this.isConnecting) {
            console.log('Connection attempt already in progress, skipping');
            return;
        }
        
        try {
            console.log(`Attempting to connect to backend at ${this.url}`);
            
            // Set connecting flag
            this.isConnecting = true;
            
            // Show connecting status during connection attempt
            this.showConnectingStatus();
            
            this.socket = new WebSocket(this.url);
            
            this.socket.onopen = () => {
                console.log('WebSocket connected successfully');
                this.isConnecting = false;
                this.reconnectAttemptCount = 0;
                
                // Hide status indicators when connected
                this.hideAllStatus();
                
                // Clear any reconnect timer
                this.clearReconnectTimer();
                
                this.sendEvent({ event: 'playerReady' });
            };
            
            this.socket.onmessage = (event) => {
                this.handleCommand(event.data);
            };
            
            this.socket.onclose = () => {
                console.log('WebSocket connection closed');
                this.isConnecting = false;
                this.showOfflineStatus();
                
                // Ensure idle video is playing if needed
                if (this.player.currentState !== 'idle') {
                    this.player.returnToIdle('auto-reconnect');
                }
                
                // Schedule next reconnection attempt
                this.scheduleReconnect();
            };
            
            this.socket.onerror = (error) => {
                console.error('WebSocket error:', error);
                this.isConnecting = false;
                this.showOfflineStatus();
            };
            
        } catch (error) {
            console.error('WebSocket connection error:', error);
            this.isConnecting = false;
            this.showOfflineStatus();
            this.scheduleReconnect();
        }
    }
    
    /**
     * Clear any existing reconnect timer
     */
    clearReconnectTimer() {
        if (this.reconnectTimer) {
            console.log('Clearing existing reconnect timer');
            clearTimeout(this.reconnectTimer);
            this.reconnectTimer = null;
        }
    }
    
    /**
     * Schedule a reconnection attempt
     */
    scheduleReconnect() {
        // Clear any existing timer first
        this.clearReconnectTimer();
        
        // Increment attempt counter for logging purposes
        this.reconnectAttemptCount++;
        
        console.log(`Scheduling reconnection in ${this.reconnectDelay}ms... (Attempt #${this.reconnectAttemptCount})`);
        
        // Set single reconnect timer
        this.reconnectTimer = setTimeout(() => {
            console.log('Reconnection timer triggered, attempting connection');
            this.connect();
        }, this.reconnectDelay);
    }
    
    /**
     * Show the offline status
     */
    showOfflineStatus() {
        if (this.statusOffline) {
            this.statusOffline.style.display = 'block';
        }
        if (this.statusConnecting) {
            this.statusConnecting.style.display = 'none';
        }
    }
    
    /**
     * Show the connecting status
     */
    showConnectingStatus() {
        if (this.statusConnecting) {
            this.statusConnecting.style.display = 'block';
        }
        if (this.statusOffline) {
            this.statusOffline.style.display = 'none';
        }
    }
    
    /**
     * Hide all status indicators
     */
    hideAllStatus() {
        if (this.statusOffline) {
            this.statusOffline.style.display = 'none';
        }
        if (this.statusConnecting) {
            this.statusConnecting.style.display = 'none';
        }
    }
    
    /**
     * Handle incoming commands from the server
     * @param {string} message - JSON message from server
     */
    handleCommand(message) {
        try {
            const command = JSON.parse(message);
            console.log('Received command:', command);
            
            const { cmd, id, params } = command;
            
            switch (cmd) {
                case 'initialize':
                    this.player.initialize(params.idleVideo, id);
                    break;
                    
                case 'play':
                    this.player.playVideos(params.videos, false, id);
                    break;
                    
                case 'buttIn':
                    this.player.playVideos(params.videos, true, id);
                    break;
                    
                case 'avatarSpeak':
                    this.player.avatarSpeak(params.text, params.emotion, false, id);
                    break;
                    
                case 'avatarButtIn':
                    this.player.avatarSpeak(params.text, params.emotion, true, id);
                    break;
                    
                case 'returnToIdle':
                    this.player.returnToIdle(id);
                    break;
                    
                case 'stop':
                    this.player.stop(id);
                    break;
                    
                case 'preload':
                    this.player.preloadVideos(params.videos, id);
                    break;
                    
                default:
                    console.warn('Unknown command:', cmd);
                    this.sendEvent({
                        event: 'error',
                        error: `Unknown command: ${cmd}`,
                        id: id
                    });
            }
        } catch (error) {
            console.error('Error processing command:', error);
        }
    }
    
    /**
     * Send an event to the server
     * @param {object} event - Event object to send
     */
    sendEvent(event) {
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            try {
                this.socket.send(JSON.stringify(event));
            } catch (error) {
                console.error('Error sending event:', error);
            }
        } else {
            console.warn('Cannot send event, WebSocket not connected');
        }
    }
}