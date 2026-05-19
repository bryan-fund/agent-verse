import { Actor } from "./actor";
export class Player extends Actor {
  private keyW: Phaser.Input.Keyboard.Key;
  private keyA: Phaser.Input.Keyboard.Key;
  private keyS: Phaser.Input.Keyboard.Key;
  private keyD: Phaser.Input.Keyboard.Key;

  constructor(scene: Phaser.Scene, x: number, y: number, frame: number = 0) {
    super(scene, x, y, "trait-characters", frame);

    this.setName("Brendan");
    this.setScale(2);

    // Keys
    this.initKeyboard();

    // PHYSICS
    this.getBody().setSize(12, 12);
    this.getBody().setOffset(2, 2);
    this.setOrigin(0, 0);

    // ANIMATIONS
    this.initAnimations();
  }

  update(): void {
    this.getBody().setVelocity(0);

    var pressed_flag = false;
    if (this.keyW.enabled && this.keyW?.isDown) {
      this.getBody().setVelocityY(-110);
      this.playDirection(0);
      pressed_flag = true;
    }

    if (this.keyA.enabled && this.keyA?.isDown) {
      this.getBody().setVelocityX(-110);
      this.playDirection(2);
      pressed_flag = true;
    }

    if (this.keyS.enabled && this.keyS?.isDown) {
      this.getBody().setVelocityY(110);
      this.playDirection(1);
      pressed_flag = true;
    }

    if (this.keyD.enabled && this.keyD?.isDown) {
      this.getBody().setVelocityX(110);
      this.playDirection(3);
      pressed_flag = true;
    }

    if (!pressed_flag) {
      this.stopDirection(1);
    }
    this.depth = this.y + 0.5 * this.height;
  }

  initKeyboard(): void {
    this.keyW = this.scene.input.keyboard!.addKey("W");
    this.keyA = this.scene.input.keyboard!.addKey("A");
    this.keyS = this.scene.input.keyboard!.addKey("S");
    this.keyD = this.scene.input.keyboard!.addKey("D");
  }
}
