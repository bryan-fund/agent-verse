import { Scene } from "phaser";

const SPRITE_FRAME = {
  width: 16,
  height: 16,
};

export class LoadingScene extends Scene {
  // private player!: GameObjects.Sprite;

  constructor() {
    super("loading-scene");
  }

  preload(): void {
    this.load.baseURL = "assets/";
    this.load.spritesheet("trait-characters", "trait-characters/characters_v3_colour.png", {
      frameWidth: SPRITE_FRAME.width,
      frameHeight: SPRITE_FRAME.height,
    });
    this.load.spritesheet("pc-vegetation", "pixel-crawler-env/vegetation_sheet.png", {
      frameWidth: 16,
      frameHeight: 16,
    });
    this.load.spritesheet("pc-farm", "pixel-crawler-env/farm_sheet.png", {
      frameWidth: 16,
      frameHeight: 16,
    });
    this.load.spritesheet("pc-furniture", "pixel-crawler-env/furniture_sheet.png", {
      frameWidth: 16,
      frameHeight: 16,
    });
    this.load.spritesheet("pc-bonfire", "pixel-crawler-env/bonfire.png", {
      frameWidth: 64,
      frameHeight: 64,
    });
    this.load.image("pc-tree-01", "pixel-crawler-env/tree_model_01.png");
    this.load.image("pc-tree-02", "pixel-crawler-env/tree_model_02.png");
    this.load.image("pc-tree-03", "pixel-crawler-env/tree_model_03.png");
    this.load.image("pc-sawmill", "pixel-crawler-env/sawmill.png");
    this.load.image("pc-anvil", "pixel-crawler-env/anvil.png");
    this.load.image("pc-cooking-station", "pixel-crawler-env/cooking_station.png");
    this.load.image("pc-furnace", "pixel-crawler-env/furnace.png");
    this.load.image("pc-build-floors", "pixel-crawler-buildings/floors.png");
    this.load.image("pc-build-props", "pixel-crawler-buildings/props.png");
    this.load.image("pc-build-roofs", "pixel-crawler-buildings/roofs.png");
    this.load.image("pc-build-shadows", "pixel-crawler-buildings/shadows.png");
    this.load.image("pc-build-walls", "pixel-crawler-buildings/walls.png");
    this.load.image("sprout-grass", "sprout-lands/grass.png");
    this.load.image("sprout-water", "sprout-lands/water.png");
    this.load.image("sprout-paths", "sprout-lands/paths.png");
    this.load.image("sprout-tilled-dirt", "sprout-lands/tilled_dirt.png");
    this.load.image("sprout-house-roof", "sprout-lands/wooden_house_roof_tileset.png");
    this.load.image("sprout-house-walls", "sprout-lands/wooden_house_walls_tileset.png");
    this.load.image("sprout-doors", "sprout-lands/doors.png");
    this.load.image("sprout-fences", "sprout-lands/fences.png");
    this.load.image("sprout-biome-things", "sprout-lands/basic_grass_biom_things.png");
    this.load.image("sprout-plants", "sprout-lands/basic_plants.png");
    this.load.image("house-blue", "houses/house_blue.png");
    this.load.image("house-brown", "houses/house_brown.png");
    this.load.image("house-green", "houses/house_green.png");
    this.load.image("house-pink", "houses/house_pink.png");
    this.load.image("house-white", "houses/house_white.png");
    this.load.image("house-yellow", "houses/house_yellow.png");
    this.load.image("house-decor-plant-porch", "houses/decor_plant_lover_porch.png");
    this.load.image("house-decor-plant-porch-bare", "houses/decor_plant_lover_porch_bare.png");
    this.load.image("house-decor-vines", "houses/decor_vines.png");
    this.load.image("house-decor-spooky", "houses/decor_spooky.png");
    this.load.image("house-decor-spiders", "houses/decor_spiders.png");
    [
      "Boy",
      "Boy2",
      "Detective",
      "FarmerBoy",
      "Girl",
      "Girl2",
      "Glasses",
      "Goblin",
      "Kid1",
      "Kid2",
      "Knight",
      "Lady",
      "Lady2",
      "Luimberjack",
      "Punk",
      "Viking",
      "Wizard1",
      "Wizard2",
      "old_man",
      "old_man2",
    ].forEach((portrait) => {
      this.load.image(`portrait-${portrait}`, `trait-portraits/${portrait}.png`);
    });

    // MESSAGE BLABK LOADING
    // this.load.spritesheet('message', 'message/message_box.png', { frameWidth: 128, frameHeight: 48 });

  }

  create(): void {
    // this.scene.start('level-1-scene');
    // this.scene.start('ui-scene');
    this.scene.start("town-scene");
    // this.scene.start("textbox-scene");
    // this.scene.start("message-scene");
  }
}
