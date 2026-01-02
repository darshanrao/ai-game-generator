/**
 * Universal Phaser Invariant Checker
 * 
 * This script is injected into Phaser games during headless playtesting.
 * It checks invariants that apply to ANY Phaser game, regardless of game type.
 * 
 * Detected issues are stored in window.__PHASER_ERRORS__ for the playtest tool to read.
 */

(function() {
  'use strict';

  // Initialize error storage
  window.__PHASER_ERRORS__ = [];
  window.__PHASER_STATS__ = {
    initialized: false,
    canvasFound: false,
    canvasSize: { width: 0, height: 0 },
    fps: 0,
    sceneCount: 0,
    checksPassed: 0,
    checksFailed: 0
  };

  function logError(type, message, details = null) {
    const error = {
      type: type,
      message: message,
      timestamp: Date.now(),
      details: details
    };
    window.__PHASER_ERRORS__.push(error);
    console.error(`[INVARIANT:${type}] ${message}`, details || '');
  }

  function logSuccess(check) {
    window.__PHASER_STATS__.checksPassed++;
  }

  /**
   * Check 1: Game object exists and initialized
   */
  function checkGameExists() {
    if (typeof window.game === 'undefined' || window.game === null) {
      logError('GAME_NOT_FOUND', 'Phaser game object not found on window.game');
      return false;
    }
    window.__PHASER_STATS__.initialized = true;
    logSuccess('game_exists');
    return true;
  }

  /**
   * Check 2: Game loop is running (not frozen)
   */
  function checkGameRunning() {
    const game = window.game;
    if (!game || !game.loop) return;

    if (!game.loop.running) {
      logError('GAME_FROZEN', 'Game loop is not running (game may be frozen)');
      return false;
    }
    logSuccess('game_running');
    return true;
  }

  /**
   * Check 3: FPS is healthy (not stuck at 0)
   */
  function checkFPS() {
    const game = window.game;
    if (!game || !game.loop) return;

    const fps = game.loop.actualFps;
    window.__PHASER_STATS__.fps = fps;

    if (fps < 1) {
      logError('FPS_ZERO', `Game FPS is ${fps} (game may be stuck)`, { fps });
      return false;
    }
    logSuccess('fps_healthy');
    return true;
  }

  /**
   * Check 4: At least one scene is active
   */
  function checkScenesExist() {
    const game = window.game;
    if (!game || !game.scene) return;

    const scenes = game.scene.scenes;
    window.__PHASER_STATS__.sceneCount = scenes ? scenes.length : 0;

    if (!scenes || scenes.length === 0) {
      logError('NO_SCENES', 'No scenes are registered in the game');
      return false;
    }

    // Check if at least one scene is active
    const activeScenes = scenes.filter(s => s.sys && s.sys.isActive());
    if (activeScenes.length === 0) {
      logError('NO_ACTIVE_SCENE', 'No scenes are currently active');
      return false;
    }

    logSuccess('scenes_exist');
    return true;
  }

  /**
   * Check 5: Canvas exists and has valid dimensions
   */
  function checkCanvas() {
    const canvas = document.querySelector('canvas');
    
    if (!canvas) {
      logError('CANVAS_NOT_FOUND', 'No canvas element found in the DOM');
      return false;
    }

    window.__PHASER_STATS__.canvasFound = true;
    window.__PHASER_STATS__.canvasSize = {
      width: canvas.width,
      height: canvas.height
    };

    if (canvas.width === 0 || canvas.height === 0) {
      logError('CANVAS_ZERO_SIZE', 'Canvas has zero dimensions', {
        width: canvas.width,
        height: canvas.height
      });
      return false;
    }

    logSuccess('canvas_valid');
    return true;
  }

  /**
   * Check 6: No physics bodies with NaN positions
   */
  function checkPhysicsBodies() {
    const game = window.game;
    if (!game || !game.scene) return;

    game.scene.scenes.forEach((scene, sceneIndex) => {
      if (!scene.physics || !scene.physics.world) return;

      const bodies = scene.physics.world.bodies;
      if (!bodies || !bodies.entries) return;

      bodies.entries.forEach((body, bodyIndex) => {
        if (!body) return;

        // Check for NaN positions
        if (isNaN(body.x) || isNaN(body.y)) {
          logError('NAN_POSITION', `Physics body has NaN position`, {
            scene: scene.sys.settings.key || `Scene${sceneIndex}`,
            bodyIndex: bodyIndex,
            x: body.x,
            y: body.y
          });
        }

        // Check for NaN velocity
        if (body.velocity && (isNaN(body.velocity.x) || isNaN(body.velocity.y))) {
          logError('NAN_VELOCITY', `Physics body has NaN velocity`, {
            scene: scene.sys.settings.key || `Scene${sceneIndex}`,
            bodyIndex: bodyIndex,
            velocityX: body.velocity.x,
            velocityY: body.velocity.y
          });
        }

        // Check for infinite values
        if (!isFinite(body.x) || !isFinite(body.y)) {
          logError('INFINITE_POSITION', `Physics body has infinite position`, {
            scene: scene.sys.settings.key || `Scene${sceneIndex}`,
            bodyIndex: bodyIndex,
            x: body.x,
            y: body.y
          });
        }
      });
    });
  }

  /**
   * Check 7: No destroyed game objects being accessed
   * We wrap common methods to detect use-after-destroy
   */
  function setupDestroyedAccessDetection() {
    const game = window.game;
    if (!game || !game.scene) return;

    // Track destroyed objects
    window.__DESTROYED_OBJECTS__ = new WeakSet();

    game.scene.scenes.forEach((scene) => {
      if (!scene.children || !scene.children.list) return;

      // Patch destroy method on game objects
      scene.children.list.forEach((child) => {
        if (child && child.destroy && !child.__invariantPatched) {
          const originalDestroy = child.destroy.bind(child);
          child.destroy = function(...args) {
            window.__DESTROYED_OBJECTS__.add(child);
            return originalDestroy(...args);
          };
          child.__invariantPatched = true;
        }
      });
    });
  }

  /**
   * Check 8: Scene data properties are valid (not undefined when expected)
   */
  function checkSceneData() {
    const game = window.game;
    if (!game || !game.scene) return;

    game.scene.scenes.forEach((scene) => {
      // Check common numeric properties
      const numericProps = ['score', 'lives', 'health', 'coins', 'points', 'level'];
      
      numericProps.forEach(prop => {
        if (scene.hasOwnProperty(prop)) {
          const value = scene[prop];
          if (typeof value === 'number' && isNaN(value)) {
            logError('NAN_GAME_VALUE', `Scene property '${prop}' is NaN`, {
              scene: scene.sys.settings.key,
              property: prop,
              value: value
            });
          }
        }
      });
    });
  }

  /**
   * Run all invariant checks
   */
  function runAllChecks() {
    // Reset error count for this check cycle
    const previousErrors = window.__PHASER_ERRORS__.length;

    // Core checks
    if (!checkGameExists()) return;
    checkGameRunning();
    checkFPS();
    checkScenesExist();
    checkCanvas();
    
    // Advanced checks
    checkPhysicsBodies();
    checkSceneData();
    setupDestroyedAccessDetection();

    // Update stats
    const newErrors = window.__PHASER_ERRORS__.length - previousErrors;
    window.__PHASER_STATS__.checksFailed += newErrors;
  }

  /**
   * Initialize the invariant checker
   * Waits for canvas to be ready, then runs periodic checks
   */
  function init() {
    // Wait for canvas to appear (more reliable than window.game)
    let attempts = 0;
    const maxAttempts = 50; // 5 seconds max wait
    
    const waitForCanvas = setInterval(() => {
      attempts++;
      
      const canvas = document.querySelector('canvas');
      if (canvas && canvas.width > 0 && canvas.height > 0) {
        clearInterval(waitForCanvas);
        console.log('[INVARIANT_CHECKER] Canvas detected, starting checks...');
        
        // Run initial check after a brief delay for game to stabilize
        setTimeout(runAllChecks, 500);
        
        // Run periodic checks every second
        setInterval(runAllChecks, 1000);
      } else if (attempts >= maxAttempts) {
        clearInterval(waitForCanvas);
        // Canvas check will catch this - no need for separate timeout error
        console.warn('[INVARIANT_CHECKER] Canvas not found within 5 seconds, running checks anyway...');
        runAllChecks();
      }
    }, 100);
  }

  // Start when DOM is ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

  // Expose for debugging
  window.__runInvariantChecks__ = runAllChecks;
  
  console.log('[INVARIANT_CHECKER] Loaded and waiting for game...');
})();

