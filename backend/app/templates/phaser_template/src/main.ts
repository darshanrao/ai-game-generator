// This file will be overwritten by the game agent
// Template entry point for Phaser 3 games

import Phaser from 'phaser';

// Import scenes here (agent will add imports)
// import { GameScene } from './scenes/GameScene';

const config: Phaser.Types.Core.GameConfig = {
  type: Phaser.AUTO,
  width: 800,
  height: 600,
  backgroundColor: '#000000',
  parent: 'game-container',
  physics: {
    default: 'arcade',
    arcade: {
      gravity: { x: 0, y: 0 },
      debug: false
    }
  },
  scene: [] // Agent will add scenes here
};

new Phaser.Game(config);

