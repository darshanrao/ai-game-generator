import Phaser from 'phaser';

class PongGame extends Phaser.Scene {
  private paddle1!: Phaser.GameObjects.Rectangle;
  private paddle2!: Phaser.GameObjects.Rectangle;
  private ball!: Phaser.GameObjects.Arc;
  private ballVelocity = { x: 300, y: 300 };
  private score1 = 0;
  private score2 = 0;
  private scoreText1!: Phaser.GameObjects.Text;
  private scoreText2!: Phaser.GameObjects.Text;
  private cursors!: Phaser.Types.Input.Keyboard.CursorObject;
  private wKey!: Phaser.Input.Keyboard.Key;
  private sKey!: Phaser.Input.Keyboard.Key;

  constructor() {
    super({ key: 'PongGame' });
  }

  create(): void {
    const { width, height } = this.cameras.main;

    // Create center line
    const centerLine = this.add.graphics();
    centerLine.lineStyle(4, 0xffffff, 0.3);
    for (let i = 0; i < height; i += 30) {
      centerLine.lineBetween(width / 2, i, width / 2, i + 15);
    }

    // Create paddles
    this.paddle1 = this.add.rectangle(30, height / 2, 15, 100, 0xffffff);
    this.paddle2 = this.add.rectangle(width - 30, height / 2, 15, 100, 0xffffff);

    // Create ball
    this.ball = this.add.circle(width / 2, height / 2, 10, 0xffffff);

    // Create score text
    this.scoreText1 = this.add.text(width / 4, 50, '0', {
      fontSize: '64px',
      color: '#ffffff',
      fontFamily: 'Arial'
    }).setOrigin(0.5);

    this.scoreText2 = this.add.text(3 * width / 4, 50, '0', {
      fontSize: '64px',
      color: '#ffffff',
      fontFamily: 'Arial'
    }).setOrigin(0.5);

    // Setup input
    this.cursors = this.input.keyboard!.createCursorKeys();
    this.wKey = this.input.keyboard!.addKey(Phaser.Input.Keyboard.KeyCodes.W);
    this.sKey = this.input.keyboard!.addKey(Phaser.Input.Keyboard.KeyCodes.S);

    // Add instructions
    this.add.text(width / 2, height - 30, 'Player 1: W/S | Player 2: Arrow Keys', {
      fontSize: '20px',
      color: '#ffffff',
      fontFamily: 'Arial'
    }).setOrigin(0.5);
  }

  update(time: number, delta: number): void {
    const { width, height } = this.cameras.main;
    const paddleSpeed = 500;

    // Player 1 controls (W/S)
    if (this.wKey.isDown && this.paddle1.y > 50) {
      this.paddle1.y -= paddleSpeed * (delta / 1000);
    } else if (this.sKey.isDown && this.paddle1.y < height - 50) {
      this.paddle1.y += paddleSpeed * (delta / 1000);
    }

    // Player 2 controls (Arrow keys)
    if (this.cursors.up.isDown && this.paddle2.y > 50) {
      this.paddle2.y -= paddleSpeed * (delta / 1000);
    } else if (this.cursors.down.isDown && this.paddle2.y < height - 50) {
      this.paddle2.y += paddleSpeed * (delta / 1000);
    }

    // Move ball
    this.ball.x += this.ballVelocity.x * (delta / 1000);
    this.ball.y += this.ballVelocity.y * (delta / 1000);

    // Ball collision with top and bottom walls
    if (this.ball.y <= 10 || this.ball.y >= height - 10) {
      this.ballVelocity.y *= -1;
      this.ball.y = Phaser.Math.Clamp(this.ball.y, 10, height - 10);
    }

    // Ball collision with paddles
    if (this.checkPaddleCollision(this.paddle1) || this.checkPaddleCollision(this.paddle2)) {
      this.ballVelocity.x *= -1.05; // Slightly increase speed
      this.ballVelocity.y *= 1.05;

      // Add some randomness to the angle
      this.ballVelocity.y += (Math.random() - 0.5) * 100;
    }

    // Score points
    if (this.ball.x < 0) {
      this.score2++;
      this.updateScore();
      this.resetBall();
    } else if (this.ball.x > width) {
      this.score1++;
      this.updateScore();
      this.resetBall();
    }
  }

  private checkPaddleCollision(paddle: Phaser.GameObjects.Rectangle): boolean {
    const ballBounds = this.ball.getBounds();
    const paddleBounds = paddle.getBounds();
    return Phaser.Geom.Intersects.RectangleToRectangle(ballBounds, paddleBounds);
  }

  private resetBall(): void {
    const { width, height } = this.cameras.main;
    this.ball.setPosition(width / 2, height / 2);

    // Random direction
    const angle = (Math.random() - 0.5) * Math.PI / 3;
    const direction = Math.random() < 0.5 ? 1 : -1;
    const speed = 300;

    this.ballVelocity.x = Math.cos(angle) * speed * direction;
    this.ballVelocity.y = Math.sin(angle) * speed;
  }

  private updateScore(): void {
    this.scoreText1.setText(this.score1.toString());
    this.scoreText2.setText(this.score2.toString());
  }
}

const config: Phaser.Types.Core.GameConfig = {
  type: Phaser.AUTO,
  width: 800,
  height: 600,
  backgroundColor: '#000000',
  parent: 'game-container',
  scene: [PongGame]
};

new Phaser.Game(config);
