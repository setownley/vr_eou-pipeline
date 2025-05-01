 // dmr-player.js  ──────────────────────────────────────────
/**
 * Core dual-video player for Digital Medical Receptionist
 * Implements dual-video approach for seamless transitions
 * Cross-fade duration between clips (ms)
 */
const DEFAULT_CROSSFADE_MS = 0;   // ← make it yours

class DMRPlayer {
	/**
	* @param {HTMLElement} container
	* @param {number} [crossfadeMs=DEFAULT_CROSSFADE_MS] – fade length
	*/
	constructor(container, crossfadeMs = DEFAULT_CROSSFADE_MS) {
		this.crossfadeMs = crossfadeMs;
        // Create two video elements
        this.videoA = document.createElement('video');
        this.videoB = document.createElement('video');
        
        // Configure both videos
        [ this.videoA, this.videoB ].forEach(video => {
		  video.style.position   = 'absolute';
		  video.style.width      = '100%';
		  video.style.height     = '100%';
		  video.style.opacity    = '0';
		  video.style.transition = `opacity ${this.crossfadeMs}ms linear`; // ★ NEW
		  video.playsInline      = true;
		  video.style.transform  = 'translateZ(0)';   // GPU layer
		  video.style.willChange = 'opacity';
		  container.appendChild(video);
		});
        
        // Track which video is currently active/visible
        this.activeVideo = this.videoA;
        this.inactiveVideo = this.videoB;
        
        // Track player state
        this.currentState = 'stopped';
        this.videoQueue = [];
        this.isProcessingQueue = false;
        
        // Track command IDs
        this.currentCommandId = null;
        
        // Event callback
        this.onEvent = null;
        
        // Storage for preloaded videos
        this._preloadedVideos = [];
        
        // Initialize WebRTC (if needed)
        this.initWebRTC();
        
        // Minimal fix: Add activeSequenceId to track the current sequence
        this.activeSequenceId = null;
    }
    
    /**
     * Initialize the player with idle video
     * @param {string} idleVideoPath - Path to idle video
     * @param {string} commandId - Unique ID for this command
     */
    async initialize(idleVideoPath, commandId) {
        console.log(`[DEBUG] Initializing player with idle video: ${idleVideoPath}`);
        this.idleVideoPath = idleVideoPath;
        
        try {
            await this.startIdleLoop(commandId);
        } catch (error) {
            console.error(`[ERROR] Failed to initialize player: ${error.message}`, error);
            this.fireEvent('error', { error: `Failed to initialize: ${error.message}` }, commandId);
        }
    }
    
    /**
     * Start the idle loop video
     * @param {string} commandId - Unique ID for this command
     */
    async startIdleLoop(commandId) {
        console.log(`[DEBUG] Starting idle video: ${this.idleVideoPath}`);
        
        // Reset state
        this.currentState = 'idle';
        this.currentCommandId = commandId;
        
        // Minimal fix: Clear active sequence ID on return to idle
        this.activeSequenceId = null;
        
        // Check if file exists before setting source
        console.log(`[DEBUG] Checking if idle video file exists: ${this.idleVideoPath}`);
        
        // Set source for idle video - make sure path is correct and not undefined
        if (!this.idleVideoPath || this.idleVideoPath === 'undefined') {
            console.error(`[ERROR] Invalid idle video path: ${this.idleVideoPath}`);
            // Use relative path to videos folder
            this.idleVideoPath = './videos/idle.webm'; // Set a default path with proper relative path
            console.log(`[DEBUG] Reset to default path: ${this.idleVideoPath}`);
        }
        
        this.activeVideo.src = this.idleVideoPath;
        this.activeVideo.loop = true;
        this.activeVideo.muted = true; // Mute to avoid autoplay restrictions
        this.activeVideo.controls = false; // Remove controls
        
        console.log(`[DEBUG] Video element:`, {
            src: this.activeVideo.src,
            readyState: this.activeVideo.readyState,
            networkState: this.activeVideo.networkState,
            error: this.activeVideo.error
        });
        
        try {
            console.log(`[DEBUG] Waiting for video to be ready...`);
            // Wait for video to be ready
            await this.waitForVideoReady(this.activeVideo);
            
            console.log(`[DEBUG] Video ready, trying to play...`);
            // Start playback
            try {
                const playPromise = this.activeVideo.play();
                if (playPromise !== undefined) {
                    playPromise.then(() => {
                        console.log(`[DEBUG] Playback started successfully`);
                        this.activeVideo.style.opacity = '1';
                        // Fire event
                        this.fireEvent('returnedToIdle', {}, commandId);
                    }).catch(error => {
                        console.error(`[ERROR] Playback failed: ${error.message}`, error);
                        
                        // Try again with user interaction simulation
                        console.log(`[DEBUG] Adding click handler to try playback again`);
                        const container = this.activeVideo.parentElement;
                        if (container) {
                            const playMessage = document.createElement('div');
                            playMessage.style.position = 'absolute';
                            playMessage.style.top = '50%';
                            playMessage.style.left = '50%';
                            playMessage.style.transform = 'translate(-50%, -50%)';
                            playMessage.style.color = 'white';
                            playMessage.style.backgroundColor = 'rgba(0,0,0,0.7)';
                            playMessage.style.padding = '20px';
                            playMessage.style.borderRadius = '10px';
                            playMessage.style.cursor = 'pointer';
                            playMessage.style.zIndex = '1000';
                            playMessage.textContent = 'Click to start idle video';
                            
                            container.appendChild(playMessage);
                            
                            playMessage.addEventListener('click', () => {
                                this.activeVideo.play().then(() => {
                                    console.log(`[DEBUG] Playback started after user interaction`);
                                    this.activeVideo.style.opacity = '1';
                                    playMessage.remove();
                                    this.fireEvent('returnedToIdle', {}, commandId);
                                }).catch(err => {
                                    console.error(`[ERROR] Playback still failed after user interaction: ${err.message}`);
                                    this.fireEvent('error', { error: `Playback still failed: ${err.message}` }, commandId);
                                });
                            });
                        }
                        
                        this.fireEvent('error', { error: `Playback failed: ${error.message}` }, commandId);
                    });
                } else {
                    console.log(`[DEBUG] Play promise undefined, assuming playback started`);
                    this.activeVideo.style.opacity = '1';
                    // Fire event
                    this.fireEvent('returnedToIdle', {}, commandId);
                }
            } catch (playError) {
                console.error(`[ERROR] Exception during play(): ${playError.message}`, playError);
                this.fireEvent('error', { error: `Play exception: ${playError.message}` }, commandId);
            }
        } catch (error) {
            console.error(`[ERROR] Video not ready: ${error.message}`);
            this.fireEvent('error', { error: error.message }, commandId);
            
            // Try to create a fallback message
            const fallbackDiv = document.createElement('div');
            fallbackDiv.style.position = 'absolute';
            fallbackDiv.style.top = '0';
            fallbackDiv.style.left = '0';
            fallbackDiv.style.width = '100%';
            fallbackDiv.style.height = '100%';
            fallbackDiv.style.display = 'flex';
            fallbackDiv.style.alignItems = 'center';
            fallbackDiv.style.justifyContent = 'center';
            fallbackDiv.style.color = 'white';
            fallbackDiv.style.backgroundColor = '#2c3e50';
            fallbackDiv.style.fontSize = '24px';
            fallbackDiv.textContent = `Could not load idle video (${this.idleVideoPath})`;
            
            // Find the container and add the fallback message
            const container = this.activeVideo.parentElement;
            if (container) {
                container.appendChild(fallbackDiv);
            }
        }
    }
    
    /**
     * Play a sequence of videos
     * @param {string[]} videoList - List of video paths to play
     * @param {boolean} immediate - If true, interrupt current playback
     * @param {string} commandId - Unique ID for this command
     */
    async playVideos(videoList, immediate, commandId) {
        if (!videoList || videoList.length === 0) {
            this.fireEvent('error', { error: 'No videos provided' }, commandId);
            return;
        }
        
        if (immediate || this.currentState === 'idle') {
            // Immediate playback
            await this.playVideoImmediate(videoList, commandId);
        } else {
            // Queue for later
            this.videoQueue = {
                type: 'video',
                videos: videoList,
                commandId: commandId
            };
            console.log('Videos queued for playback after current content');
        }
    }
    
    /**
     * Immediately play a video (interrupting current content)
     * @param {string[]} videoList - List of video paths to play
     * @param {string} commandId - Unique ID for this command
     */
    /**
	 * Immediately play a video (interrupting current content)
	 * Frame-accurate swap via requestVideoFrameCallback — Chrome-only
	 */
	async playVideoImmediate(videoList, commandId) {
		const firstVideo      = videoList[0];
		const remainingVideos = videoList.slice(1);

		console.log(`[IMMEDIATE] Starting immediate video playback: ${firstVideo}`);

		/*–– housekeeping ––*/
		this.videoQueue     = [];
		this.activeSequenceId = commandId;
		this.currentState     = 'playing';
		this.currentCommandId = commandId;

		/*–– clear any lingering onended from current active video ––*/
		if (this.activeVideo) this.activeVideo.onended = null;                 // ★ NEW

		try {
			/*–– prep inactive video ––*/
			this.inactiveVideo.src   = firstVideo;
			this.inactiveVideo.loop  = false;
			this.inactiveVideo.muted = false;

			if (remainingVideos.length) this.preloadNextVideoInBackground(remainingVideos[0]);

			/*–– ensure ready ––*/
			await new Promise((resolve, reject) => {
				const check = () => {
					if (this.inactiveVideo.readyState >= 4) return resolve();
					if (this.inactiveVideo.error)           return reject(this.inactiveVideo.error);
					setTimeout(check, 50);
				};
				this.inactiveVideo.addEventListener('canplaythrough', resolve, { once: true });
				this.inactiveVideo.addEventListener('error', reject, { once: true });
				check();
			});

			/*–– pre-decode one full GOP ––*/
			await this.inactiveVideo.play();
			this.inactiveVideo.pause();
			this.inactiveVideo.currentTime = 0;

			/*–– wait until buffer ≥ HAVE_FUTURE_DATA (3) ––*/                 // ★ NEW
			while (this.inactiveVideo.readyState < 3) {
				await new Promise(r => setTimeout(r, 30));
			}

			/*–– start playback ––*/
			const playPromise = this.inactiveVideo.play();

			/*–– frame-accurate swap ––*/                                       // ★ NEW
			this.inactiveVideo.requestVideoFrameCallback(() => {
				console.log('[TIMING] Frame swap OK for', this.inactiveVideo.src);
				// NEW — one-frame overlap, no flash, still a hard cut
				this.inactiveVideo.style.opacity = '1';        // Step 1
				requestAnimationFrame(() => {                  // wait 1 vsync
					this.activeVideo.style.opacity = '0';      // Step 2
					this.swapVideos();                         // maintain references
				});                                               // logical swap after pixels visible
			});

			await playPromise;
			this.fireEvent('videoStarted', { video: firstVideo, index: 0, total: videoList.length }, commandId);

			/*–– onended ––*/
			this.inactiveVideo.onended = () => {
				if (remainingVideos.length) {
					this.playNextInSequence(remainingVideos, commandId, 1, videoList.length);
				} else {
					if (videoList.length > 1) this.fireEvent('sequenceEnded', {}, commandId);
					this.returnToIdle(commandId);
				}
			};
		} catch (err) {
			console.error('[IMMEDIATE] ERROR:', err);
			this.fireEvent('error', { error: err.message }, commandId);
			remainingVideos.length
				? this.playNextInSequence(remainingVideos, commandId, 1, videoList.length)
				: this.returnToIdle(commandId);
		}
	}

    
    /**
     * Preload a video in the background
     * @param {string} videoPath - Path to the video to preload
     */
    preloadNextVideoInBackground(videoPath) {
        console.log(`Preloading next video: ${videoPath}`);
        const video = document.createElement('video');
        video.style.display = 'none';
        video.preload = 'auto';
        video.src = videoPath;
        video.load(); // Force loading to start
        document.body.appendChild(video);
        
        // Store reference to remove later
        this._preloadedVideos = this._preloadedVideos || [];
        this._preloadedVideos.push(video);
        
        // Clean up preloaded videos periodically
        if (this._preloadedVideos.length > 5) {
            const oldVideo = this._preloadedVideos.shift();
            document.body.removeChild(oldVideo);
        }
    }
	
	
	async playNextInSequence(videoList, commandId, index, total) {
		if (this.activeSequenceId !== commandId) return; // interrupted

		const nextVideo        = videoList[0];
		const remainingVideos  = videoList.slice(1);

		/*–– clear any lingering onended ––*/                                   // ★ NEW
		if (this.activeVideo) this.activeVideo.onended = null;

		try {
			/*–– prep inactive video ––*/
			this.inactiveVideo.src   = nextVideo;
			this.inactiveVideo.loop  = false;
			this.inactiveVideo.muted = false;

			if (remainingVideos.length) this.preloadNextVideoInBackground(remainingVideos[0]);

			/*–– ensure ready ––*/
			await new Promise((resolve, reject) => {
				const check = () => {
					if (this.inactiveVideo.readyState >= 4) return resolve();
					if (this.inactiveVideo.error)           return reject(this.inactiveVideo.error);
					setTimeout(check, 50);
				};
				this.inactiveVideo.addEventListener('canplaythrough', resolve, { once: true });
				this.inactiveVideo.addEventListener('error', reject, { once: true });
				check();
			});

			/*–– pre-decode ––*/
			await this.inactiveVideo.play();
			this.inactiveVideo.pause();
			this.inactiveVideo.currentTime = 0;

			/*–– wait until buffer ≥ HAVE_FUTURE_DATA ––*/                      // ★ NEW
			while (this.inactiveVideo.readyState < 3) {
				await new Promise(r => setTimeout(r, 30));
			}

			/*–– start playback ––*/
			const playPromise = this.inactiveVideo.play();

			/*–– frame-accurate swap ––*/                                       // ★ NEW
			this.inactiveVideo.requestVideoFrameCallback(() => {
				console.log('[TIMING] Frame swap OK for', this.inactiveVideo.src);
				// NEW — one-frame overlap, no flash, still a hard cut
				this.inactiveVideo.style.opacity = '1';        // Step 1
				requestAnimationFrame(() => {                  // wait 1 vsync
					this.activeVideo.style.opacity = '0';      // Step 2
					this.swapVideos();                         // maintain references
				});
			});

			await playPromise;
			this.fireEvent('videoStarted', { video: nextVideo, index, total }, commandId);

			this.inactiveVideo.onended = () => {
				remainingVideos.length
					? this.playNextInSequence(remainingVideos, commandId, index + 1, total)
					: (this.fireEvent('sequenceEnded', {}, commandId), this.returnToIdle(commandId));
			};
		} catch (err) {
			console.error('[SEQUENCE] ERROR:', err);
			this.fireEvent('error', { error: err.message }, commandId);
			remainingVideos.length
				? this.playNextInSequence(remainingVideos, commandId, index + 1, total)
				: this.returnToIdle(commandId);
		}
	}
    
    /**
     * Return to idle loop
     * @param {string} commandId - Unique ID for this command
     */
    async returnToIdle(commandId) {
		console.log('Returning to idle loop');

		/*–– clear queue & sequence ––*/
		this.videoQueue      = [];
		this.activeSequenceId = null;

		if (this.currentState === 'idle') return;                 // already there

		/*–– stop audio on active clip ––*/
		this.activeVideo.muted  = true;
		if (this.activeVideo) this.activeVideo.onended = null;    // clear stale handler

		try {
			/*–– prepare inactive video with idle clip ––*/
			this.inactiveVideo.srcObject = null;
			this.inactiveVideo.src   = this.idleVideoPath;
			this.inactiveVideo.loop  = true;
			this.inactiveVideo.muted = false;

			/*–– wait until fully buffered ––*/
			await new Promise((resolve, reject) => {
				const check = () => {
					if (this.inactiveVideo.readyState >= 4) return resolve();
					if (this.inactiveVideo.error)           return reject(this.inactiveVideo.error);
					setTimeout(check, 50);
				};
				this.inactiveVideo.addEventListener('canplaythrough', resolve, { once: true });
				this.inactiveVideo.addEventListener('error', reject, { once: true });
				check();
			});

			/*–– pre-decode first GOP ––*/
			await this.inactiveVideo.play();
			this.inactiveVideo.pause();
			this.inactiveVideo.currentTime = 0;

			while (this.inactiveVideo.readyState < 3) {           // HAVE_FUTURE_DATA
				await new Promise(r => setTimeout(r, 30));
			}

			/*–– start playback ––*/
			const playPromise = this.inactiveVideo.play();

			/*–– frame-accurate swap ––*/
			this.inactiveVideo.requestVideoFrameCallback(() => {
				console.log('[TIMING] Frame swap OK for idle');
				this.inactiveVideo.style.opacity = '1';
				this.activeVideo .style.opacity = '0';
				this.swapVideos();                                 // maintain references
			});

			await playPromise;

			/*–– fully stop previous clip ––*/
			if (this.activeVideo.srcObject) {
				this.activeVideo.srcObject = null;
			} else {
				this.activeVideo.pause();
				this.activeVideo.currentTime = 0;
			}

			/*–– update state & fire event ––*/
			this.currentState = 'idle';
			this.fireEvent('returnedToIdle', {}, commandId || this.currentCommandId);

		} catch (err) {
			console.error('ERROR returning to idle:', err);
			this.fireEvent('error', { error: err.message }, commandId || this.currentCommandId);
			setTimeout(() => this.returnToIdle(commandId), 1000); // retry
		}
	}
    
    /**
     * Stop all playback
     * @param {string} commandId - Unique ID for this command
     */
    stop(commandId) {
        console.log('Stopping all playback');
        
        // Clear any queued content
        this.videoQueue = [];
        
        // Minimal fix: Clear active sequence ID
        this.activeSequenceId = null;
        
        // Stop both videos
        this.videoA.pause();
        this.videoB.pause();
        
        // Hide both videos
        this.videoA.style.opacity = '0';
        this.videoB.style.opacity = '0';
        
        // Update state
        this.currentState = 'stopped';
        
        // Fire event
        this.fireEvent('stopped', {}, commandId);
    }
    
    /**
     * Preload videos into browser cache
     * @param {string[]} videoList - List of videos to preload
     * @param {string} commandId - Unique ID for this command
     */
    preloadVideos(videoList, commandId) {
        console.log(`Preloading videos: ${videoList.join(', ')}`);
        
        // Create hidden video elements for preloading
        videoList.forEach(videoPath => {
            const preloadVideo = document.createElement('video');
            preloadVideo.style.display = 'none';
            preloadVideo.preload = 'auto';
            preloadVideo.src = videoPath;
            document.body.appendChild(preloadVideo);
            
            // Load the video
            preloadVideo.load();
            
            // Remove after preloading (5 seconds should be enough)
            setTimeout(() => {
                document.body.removeChild(preloadVideo);
            }, 5000);
        });
        
        // Fire event
        this.fireEvent('videosPreloaded', { videos: videoList }, commandId);
    }
    
    /**
     * Wait for a video to be ready to play
     * @param {HTMLVideoElement} videoElement - The video element to check
     * @returns {Promise} Resolves when video is ready
     */
    waitForVideoReady(videoElement) {
        return new Promise((resolve, reject) => {
            console.log(`[DEBUG] waitForVideoReady called, current readyState: ${videoElement.readyState}`);
            console.log(`[DEBUG] Video src: ${videoElement.src}`);
            console.log(`[DEBUG] Video networkState: ${videoElement.networkState}`);
            
            if (videoElement.error) {
                console.error(`[DEBUG] Video already has error:`, videoElement.error);
                reject(new Error(`Video already has error: ${videoElement.error.code} - ${videoElement.error.message}`));
                return;
            }
            
            const onCanPlay = () => {
                console.log(`[DEBUG] canplaythrough event fired`);
                resolve();
            };
            
            const onCanPlayStart = () => {
                console.log(`[DEBUG] canplay event fired`);
                if (videoElement.readyState >= 3) {
                    resolve();
                }
            };
            
            const onError = (e) => {
                const errorDetails = e.target.error ? 
                    `${e.target.error.code} - ${e.target.error.message}` : 
                    'Unknown error';
                console.error(`[DEBUG] Video error event:`, errorDetails);
                reject(new Error(`Failed to load video: ${errorDetails}`));
            };
            
            const onLoadError = () => {
                console.error(`[DEBUG] Video load error:`, videoElement.error);
                if (videoElement.error) {
                    reject(new Error(`Video load error: ${videoElement.error.code} - ${videoElement.error.message}`));
                } else {
                    reject(new Error('Unknown video load error'));
                }
            };
            
            // Add event listeners
            videoElement.addEventListener('canplaythrough', onCanPlay, { once: true });
            videoElement.addEventListener('canplay', onCanPlayStart, { once: true });
            videoElement.addEventListener('error', onError, { once: true });
            videoElement.addEventListener('stalled', () => console.log(`[DEBUG] Video stalled`));
            videoElement.addEventListener('suspend', () => console.log(`[DEBUG] Video suspended`));
            videoElement.addEventListener('waiting', () => console.log(`[DEBUG] Video waiting`));
            videoElement.addEventListener('loadeddata', () => console.log(`[DEBUG] Video loadeddata event, readyState: ${videoElement.readyState}`));
            
            // If video already has error
            if (videoElement.error) {
                onLoadError();
                return;
            }
            
            // If video is already loaded
            if (videoElement.readyState >= 4) {
                console.log(`[DEBUG] Video already ready (readyState: ${videoElement.readyState})`);
                resolve();
                return;
            } else if (videoElement.readyState >= 3) {
                console.log(`[DEBUG] Video enough data to start (readyState: ${videoElement.readyState})`);
                resolve();
                return;
            }
            
            // Explicitly load the video
            console.log(`[DEBUG] Calling video.load()`);
            videoElement.load();
            
            // Safety timeout to prevent hanging
            setTimeout(() => {
                console.log(`[DEBUG] waitForVideoReady timeout reached, readyState: ${videoElement.readyState}`);
                if (videoElement.error) {
                    onLoadError();
                } else if (videoElement.readyState >= 3) {
                    console.log('[DEBUG] Video has enough data to start, proceeding anyway');
                    resolve();
                } else if (videoElement.readyState >= 2) {
                    console.log('[DEBUG] Video has some data but not enough, proceeding anyway with warning');
                    resolve();
                } else {
                    console.error(`[DEBUG] Video load timeout, readyState too low: ${videoElement.readyState}`);
                    reject(new Error(`Timeout loading video, readyState: ${videoElement.readyState}`));
                }
            }, 5000);
        });
    }
    
    /**
     * Switch to WebRTC avatar and have it speak
     * @param {string} text - Text for the avatar to speak
     * @param {string} emotion - Emotion to display (e.g., "happy", "concerned")
     * @param {boolean} immediate - If true, interrupt current playback
     * @param {string} commandId - Unique ID for this command
     */
    async avatarSpeak(text, emotion, immediate, commandId) {
        if (immediate || this.currentState === 'idle') {
            // Immediate avatar activation
            await this.avatarSpeakImmediate(text, emotion, commandId);
        } else {
            // Queue for later
            this.videoQueue = {
                type: 'avatar',
                text: text,
                emotion: emotion,
                commandId: commandId
            };
            console.log('Avatar speech queued for after current content');
        }
    }
    
    /**
     * Immediately switch to avatar (interrupting current content)
     * @param {string} text - Text for the avatar to speak
     * @param {string} emotion - Emotion to display
     * @param {string} commandId - Unique ID for this command
     */
    async avatarSpeakImmediate(text, emotion, commandId) {
        console.log(`Switching to WebRTC avatar: "${text}"`);
        
        // This implementation depends on the WebRTC integration
        // For now, we'll simulate with a blue screen
        
        // Clear any queued content
        this.videoQueue = [];
        
        // Minimal fix: Update active sequence ID and log if interrupting
        if (this.activeSequenceId && this.activeSequenceId !== commandId) {
            console.log(`Interrupting previous sequence: ${this.activeSequenceId} with avatar command: ${commandId}`);
            this.activeSequenceId = commandId;
        }
        
        // Immediately mute current video to stop sound
        this.activeVideo.muted = true;
        
        // Update state
        this.currentState = 'avatar';
        this.currentCommandId = commandId;
        
        try {
            // In a real implementation, this would connect to HeyGen
            // For now, create a fake avatar display with canvas
            
            // Create canvas for the fake avatar
            const canvas = document.createElement('canvas');
            canvas.width = 640;
            canvas.height = 360;
            
            // Create a MediaStream from the canvas
            const ctx = canvas.getContext('2d');
            ctx.fillStyle = '#3498db'; // Blue background
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            
            // Add text
            ctx.fillStyle = 'white';
            ctx.font = '24px Arial';
            ctx.textAlign = 'center';
            ctx.fillText('WebRTC Avatar', canvas.width/2, canvas.height/2 - 40);
            ctx.font = '18px Arial';
            ctx.fillText(`"${text}"`, canvas.width/2, canvas.height/2 + 20);
            ctx.font = '16px Arial';
            ctx.fillText(`Emotion: ${emotion || 'neutral'}`, canvas.width/2, canvas.height/2 + 60);
            
            // Create a stream from the canvas
            const fakeStream = canvas.captureStream();
            
            // Apply to inactive video
            this.inactiveVideo.srcObject = fakeStream;
            this.inactiveVideo.loop = false;
            this.inactiveVideo.muted = false;
            
            // Wait for video to be ready
            await new Promise((resolve, reject) => {
                this.inactiveVideo.addEventListener('canplaythrough', resolve, { once: true });
                this.inactiveVideo.addEventListener('error', reject, { once: true });
                
                // Safety timeout
                setTimeout(() => {
                    if (this.inactiveVideo.readyState >= 2) {
                        resolve();
                    } else {
                        reject(new Error('Timeout waiting for avatar to be ready'));
                    }
                }, 5000);
            });
            
            // Fire event
            this.fireEvent('avatarReady', {}, commandId);
            
            // Play and show
            await this.inactiveVideo.play();
            this.inactiveVideo.style.opacity = '1';
            this.activeVideo.style.opacity = '0';
            
            // Fire speaking started event
            this.fireEvent('avatarSpeakingStarted', {}, commandId);
            
            // Swap references
            this.swapVideos();
            
            // Simulate speech duration (3-10 seconds based on text length)
            const speechDuration = Math.min(10000, Math.max(3000, text.length * 100));
            
            // Animate the avatar speaking
            let speechTime = 0;
            const animateAvatar = () => {
                // Minimal fix: Check if this avatar command is still active
                if (this.activeSequenceId !== commandId) {
                    console.log(`Ignoring animation for interrupted avatar ${commandId}`);
                    // Speech complete
                    this.fireEvent('avatarSpeakingEnded', {}, commandId);
                    return;
                }
                
                if (this.currentState !== 'avatar' || speechTime >= speechDuration) {
                    // Speech complete
                    this.fireEvent('avatarSpeakingEnded', {}, commandId);
                    
                    // Return to idle
                    this.returnToIdle(commandId);
                    return;
                }
                
                // Update the animation
                speechTime += 100;
                ctx.clearRect(0, 0, canvas.width, canvas.height);
                ctx.fillStyle = '#3498db';
                ctx.fillRect(0, 0, canvas.width, canvas.height);
                
                // Mouth animation
                const mouthOpen = Math.sin(speechTime / 100) > 0;
                ctx.fillStyle = 'white';
                ctx.beginPath();
                if (mouthOpen) {
                    ctx.ellipse(canvas.width/2, canvas.height/2 + 100, 40, 20, 0, 0, Math.PI * 2);
                } else {
                    ctx.rect(canvas.width/2 - 40, canvas.height/2 + 100, 80, 5);
                }
                ctx.fill();
                
                // Add text
                ctx.fillStyle = 'white';
                ctx.font = '24px Arial';
                ctx.textAlign = 'center';
                ctx.fillText('WebRTC Avatar', canvas.width/2, canvas.height/2 - 40);
                ctx.font = '18px Arial';
                ctx.fillText(`"${text}"`, canvas.width/2, canvas.height/2 + 20);
                ctx.font = '16px Arial';
                ctx.fillText(`Emotion: ${emotion || 'neutral'}`, canvas.width/2, canvas.height/2 + 60);
                ctx.font = '14px Arial';
                ctx.fillText(`Speaking: ${Math.floor(speechTime / 1000)}s / ${Math.floor(speechDuration / 1000)}s`,
                             canvas.width/2, canvas.height/2 + 150);
                
                // Continue animation
                setTimeout(animateAvatar, 100);
            };
            
            // Start the animation
            animateAvatar();
        } catch (error) {
            console.error(`ERROR with avatar: ${error.message}`);
            this.fireEvent('error', { error: error.message }, commandId);
            
            // Fall back to idle
            this.returnToIdle(commandId);
        }
    }
    
    /**
     * Initialize WebRTC connection with HeyGen
     * In a real implementation, this would set up WebRTC
     */
    initWebRTC() {
        // This is a placeholder for the actual WebRTC implementation
        console.log('WebRTC integration would be initialized here');
        
        // In a real implementation, this would:
        // 1. Set up a connection to HeyGen's servers
        // 2. Establish a WebRTC connection
        // 3. Keep it warm for immediate use
    }
    
    /**
     * Swap active and inactive video references
     */
    swapVideos() {
        const temp = this.activeVideo;
        this.activeVideo = this.inactiveVideo;
        this.inactiveVideo = temp;
    }
    
    /**
     * Fire an event to the callback
     * @param {string} eventName - Name of the event
     * @param {object} data - Event data
     * @param {string} commandId - ID of the command that triggered this event
     */
    fireEvent(eventName, data, commandId) {
        if (typeof this.onEvent === 'function') {
            const event = {
                event: eventName,
                data: data
            };
            
            if (commandId) {
                event.id = commandId;
            }
            
            this.onEvent(event);
        }
        
        // Also log to console
        console.log(`Event: ${eventName}`, data);
    }
    
    /**
     * Set the event callback
     * @param {function} callback - Function to call with events
     */
    setEventCallback(callback) {
        this.onEvent = callback;
    }
}

// Export the class to make it available for import
if (typeof module !== 'undefined' && module.exports) {
    module.exports = DMRPlayer;
}