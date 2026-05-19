import { Physics } from "phaser";
import { DIRECTION } from "../utils";
export class Actor extends Physics.Arcade.Sprite {
  private spriteTextureKey: string;
  private idleFrame: number;

  constructor(
    scene: Phaser.Scene,
    x: number,
    y: number,
    texture: string,
    frame?: string | number
  ) {
    super(scene, x, y, texture, frame);
    scene.add.existing(this);
    scene.physics.add.existing(this);
    this.getBody().setCollideWorldBounds(true);
    this.spriteTextureKey = texture;
    this.idleFrame = typeof frame === "number" ? frame : 0;
  }

  protected getBody(): Physics.Arcade.Body {
    return this.body as Physics.Arcade.Body;
  }

  initAnimations(): void {
    // Static sprite frame atlas; direction only affects flipping for now.
  }

  setAppearanceFrame(frame: number): void {
    this.idleFrame = frame;
    this.setTexture(this.spriteTextureKey, this.idleFrame);
  }

  faceDirection(direction: number): void {
    if (direction === DIRECTION.LEFT) {
      this.setFlipX(true);
      return;
    }
    this.setFlipX(false);
  }

  playDirection(direction: number): void {
    this.faceDirection(direction);
    this.setTexture(this.spriteTextureKey, this.idleFrame);
  }

  stopDirection(direction: number): void {
    this.faceDirection(direction);
    this.setTexture(this.spriteTextureKey, this.idleFrame);
  }
}
