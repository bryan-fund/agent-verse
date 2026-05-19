import * as Phaser from "phaser";
import { Scene, GameObjects, Physics, Math as Mathph } from "phaser";
import { Player } from "../../classes/player";
import { NPC } from "../../classes/npc";
import { DIRECTION } from "../../utils";
import {
  TextBox,
  Click,
} from "../../phaser3-rex-plugins/templates/ui/ui-components";
import UIPlugin from "../../phaser3-rex-plugins/templates/ui/ui-plugin";
import { COLOR_DARK, COLOR_LIGHT, COLOR_PRIMARY } from "../../constants";

type WorldLocation = {
  x: number;
  y: number;
  width: number;
  height: number;
  type: string;
  owner?: string;
};

type WorldZone = {
  x: number;
  y: number;
  width: number;
  height: number;
  type: string;
  color: number;
  shape?: string;
  blocked?: boolean;
  name?: string;
};

export class TownScene extends Scene {
  private timeFrame: number = 0;
  private worldRefreshFrame: number = 0;
  private isQuerying: boolean = false;

  private player!: Player;
  private npcGroup!: GameObjects.Group;
  private keySpace!: Phaser.Input.Keyboard.Key;
  private keyEnter!: Phaser.Input.Keyboard.Key;
  public rexUI!: UIPlugin;

  private worldState: any = null;
  private agentOrder: string[] = [];
  private worldGraphics!: Phaser.GameObjects.Graphics;
  private worldTexture!: Phaser.GameObjects.RenderTexture;
  private locationLabels: Phaser.GameObjects.Text[] = [];
  private environmentSprites: Phaser.GameObjects.GameObject[] = [];
  private markerTextureReady: boolean = false;
  private visibleNpcByName: Map<string, NPC> = new Map();
  private worldZones: WorldZone[] = [];
  private previousPlayerPosition: { x: number; y: number } = { x: 1200, y: 900 };
  private seenActionLogCount: number = 0;

  private merchantBoardText!: Phaser.GameObjects.Text;
  private reportBoardText!: Phaser.GameObjects.Text;
  private homesLeftText!: Phaser.GameObjects.Text;
  private homesRightText!: Phaser.GameObjects.Text;
  private villageStatusText!: Phaser.GameObjects.Text;
  private merchantActionText!: Phaser.GameObjects.Text;
  private actionEconomyText!: Phaser.GameObjects.Text;
  private houseButtons: Phaser.GameObjects.Text[] = [];
  private merchantButtons: Phaser.GameObjects.Text[] = [];
  private merchantActionButtons: Phaser.GameObjects.Text[] = [];
  private homePagerButtons: Phaser.GameObjects.Text[] = [];
  private selectedMerchant: string | null = null;
  private homePage: number = 0;

  constructor() {
    super("town-scene");
  }

  create(): void {
    this.keySpace = this.input.keyboard!.addKey("SPACE");
    this.keyEnter = this.input.keyboard!.addKey("ENTER");
    this.worldGraphics = this.add.graphics();
    this.worldGraphics.setVisible(false);
    this.worldTexture = this.add.renderTexture(0, 0, 3200, 2200).setOrigin(0, 0).setDepth(0);
    this.npcGroup = this.add.group();
    this.player = new Player(this, 1200, 900, 12);
    this.player.setDepth(80);
    this.initCamera();
    this.initPanels();
    this.bindInteraction();
    this.refreshWorldState(true);
  }

  update(time: number, delta: number): void {
    this.timeFrame += delta;
    this.worldRefreshFrame += delta;
    this.previousPlayerPosition = { x: this.player.x, y: this.player.y };
    this.player.update();
    this.constrainPlayerToWorld();
    this.npcGroup.getChildren().forEach((npc) => {
      (npc as NPC).update();
    });
    this.timeFrame = 0;

    if (this.worldRefreshFrame > 2500) {
      this.refreshWorldState();
      this.worldRefreshFrame = 0;
    }
  }

  initCamera(): void {
    this.cameras.main.setSize(this.game.scale.width, this.game.scale.height);
    this.cameras.main.setBounds(0, 0, 3200, 2200);
    this.cameras.main.startFollow(this.player, true, 0.08, 0.08);
    this.cameras.main.setZoom(1.15);
  }

  initPanels(): void {
    this.merchantBoardText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.reportBoardText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.homesLeftText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.homesRightText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.merchantActionText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.actionEconomyText = this.add
      .text(0, 0, "", {})
      .setScrollFactor(0)
      .setDepth(201)
      .setVisible(false);
    this.villageStatusText = this.add
      .text(12, 12, "Open /dashboard.html for simulation controls", {
        fontSize: "12px",
        color: "#fff7ea",
        backgroundColor: "#120c0a",
        padding: { x: 8, y: 6 },
      })
      .setScrollFactor(0)
      .setDepth(201);
  }

  bindInteraction(): void {
    this.keySpace.on("up", () => {
      const ret = getNearbyNPC(this.player, this.npcGroup);
      let npc = ret[0];
      if (npc) {
        npc = npc as NPC;
        (npc as NPC).changeDirection(ret[1]);
        (npc as NPC).setTalking(true);
        this.createInputBox(npc);
      }
    });
  }

  refreshWorldState(forceRedraw: boolean = false): void {
    fetch("http://127.0.0.1:10002/world_state")
      .then((response) => response.json())
      .then((state) => {
        const previousDay = this.worldState?.day;
        this.worldState = state;
        this.agentOrder = state.agent_order ?? [];
        if (!this.selectedMerchant) {
          const merchants = Object.keys(state.merchant_profit ?? {}).sort();
          this.selectedMerchant = merchants[0] ?? null;
        }
        this.renderWorld(forceRedraw || previousDay !== state.day);
        this.syncAgentsToWorld();
        this.showNewActionBubbles();
        this.renderPanels();
      })
      .catch(() => {
        // Backend may still be starting.
      });
  }

  renderWorld(forceRedraw: boolean): void {
    if (!this.worldState?.world_layout) return;
    if (!forceRedraw && this.locationLabels.length > 0) return;

    this.worldTexture.clear();
    this.locationLabels.forEach((label) => label.destroy());
    this.locationLabels = [];
    this.environmentSprites.forEach((sprite) => sprite.destroy());
    this.environmentSprites = [];

    const layout = this.worldState.world_layout;
    this.cameras.main.setBounds(0, 0, layout.width, layout.height);
    this.drawSproutGround(layout);
    this.drawSproutBiomes(layout);
    this.drawSproutRoads(layout);
    this.drawSproutDistricts(layout);
    this.renderLocationMarkers(layout);
  }

  drawSproutGround(layout: any): void {
    // grass.png is a 176×112 spritesheet (11×7 grid of 16px tiles).
    // Pick a few plain grass tiles and tile them across the map for a
    // natural look instead of stamping the whole sheet.
    const grassTiles = [
      { x: 0, y: 0 },    // plain grass
      { x: 16, y: 0 },   // slight variation
      { x: 0, y: 16 },   // slight variation
    ];
    const step = 32; // 16px tile scaled 2×
    for (let y = 0; y < layout.height; y += step) {
      for (let x = 0; x < layout.width; x += step) {
        const tile = grassTiles[((x / step) + (y / step) * 3) % grassTiles.length];
        this.stampCroppedTextureToWorld("sprout-grass", x, y, {
          crop: { x: tile.x, y: tile.y, width: 16, height: 16 },
          scale: 2,
          originX: 0,
          originY: 0,
        });
      }
    }
  }

  drawSproutBiomes(layout: any): void {
    this.worldZones = this.generateBiomeZones(layout);
    this.worldZones.forEach((zone) => {
      if (zone.type === "water") {
        for (let y = zone.y; y < zone.y + zone.height; y += 16) {
          for (let x = zone.x; x < zone.x + zone.width; x += 16) {
            this.stampCroppedTextureToWorld("sprout-water", x, y, {
              crop: { x: 0, y: 0, width: 16, height: 16 },
              scale: 1.8,
              originX: 0,
              originY: 0,
            });
          }
        }
      } else if (zone.type === "forest") {
        for (let y = zone.y + 20; y < zone.y + zone.height - 24; y += 42) {
          for (let x = zone.x + 20; x < zone.x + zone.width - 24; x += 46) {
            this.stampCroppedTextureToWorld("sprout-biome-things", x, y, {
              crop: { x: (Math.floor((x + y) / 46) % 3) * 16, y: 0, width: 16, height: 16 },
              scale: 2,
              originX: 0.5,
              originY: 0.5,
            });
          }
        }
      }

      if (zone.name) {
        const label = this.add.text(zone.x + 18, zone.y + 14, zone.name, {
          fontSize: "15px",
          color: "#3b2d21",
          fontStyle: "bold",
        });
        label.setDepth(35);
        this.locationLabels.push(label);
      }
    });
  }

  drawSproutRoads(layout: any): void {
    (layout.roads ?? []).forEach((road: any) => {
      const points = road.points ?? [];
      if (points.length < 2) return;
      for (let i = 0; i < points.length - 1; i++) {
        this.stampRoadSegment(points[i], points[i + 1]);
      }
    });
  }

  drawSproutDistricts(layout: any): void {
    Object.entries(layout.locations ?? {}).forEach(([name, location]: [string, WorldLocation]) => {
      if (location.type === "home") {
        this.stampCroppedTextureToWorld("sprout-tilled-dirt", location.x + 18, location.y + location.height - 34, {
          crop: { x: 0, y: 0, width: 48, height: 32 },
          scale: 1.7,
          originX: 0,
          originY: 0,
        });
      } else if (name === "Market") {
        for (let y = location.y + 8; y < location.y + location.height - 12; y += 32) {
          for (let x = location.x + 8; x < location.x + location.width - 12; x += 32) {
            this.stampCroppedTextureToWorld("sprout-paths", x, y, {
              crop: { x: 16, y: 16, width: 16, height: 16 },
              scale: 2,
              originX: 0,
              originY: 0,
            });
          }
        }
      } else if (name === "Plaza") {
        for (let y = location.y + 16; y < location.y + location.height - 16; y += 32) {
          for (let x = location.x + 16; x < location.x + location.width - 16; x += 32) {
            this.stampCroppedTextureToWorld("sprout-paths", x, y, {
              crop: { x: 0, y: 16, width: 16, height: 16 },
              scale: 2,
              originX: 0,
              originY: 0,
            });
          }
        }
      } else if (name === "Park") {
        for (let y = location.y + 18; y < location.y + location.height - 12; y += 40) {
          for (let x = location.x + 18; x < location.x + location.width - 12; x += 40) {
            this.stampCroppedTextureToWorld("sprout-biome-things", x, y, {
              crop: { x: ((x + y) % 48), y: 0, width: 16, height: 16 },
              scale: 2,
              originX: 0,
              originY: 0,
            });
          }
        }
      }
    });
  }

  createMarkerTextures(): void {
    if (this.markerTextureReady) {
      return;
    }
    const makeTexture = (
      key: string,
      width: number,
      height: number,
      draw: (gfx: Phaser.GameObjects.Graphics) => void
    ) => {
      if (this.textures.exists(key)) {
        return;
      }
      const gfx = this.add.graphics();
      gfx.setVisible(false);
      draw(gfx);
      gfx.generateTexture(key, width, height);
      gfx.destroy();
    };

    makeTexture("loc-home-marker", 64, 64, (gfx) => {
      gfx.fillStyle(0xf7f0df, 1);
      gfx.fillRoundedRect(14, 18, 36, 28, 10);
      gfx.lineStyle(2, 0x714f35, 1);
      gfx.strokeRoundedRect(14, 18, 36, 28, 10);
      gfx.fillStyle(0xbd7845, 1);
      gfx.fillTriangle(10, 22, 54, 22, 32, 8);
      gfx.fillStyle(0x8a5b36, 1);
      gfx.fillRect(27, 31, 10, 15);
      gfx.fillStyle(0x9bc4da, 1);
      gfx.fillRect(20, 26, 7, 7);
      gfx.fillRect(37, 26, 7, 7);
    });
    makeTexture("loc-market-marker", 72, 64, (gfx) => {
      gfx.fillStyle(0xf2e1b6, 1);
      gfx.fillRoundedRect(10, 20, 52, 26, 10);
      gfx.lineStyle(2, 0x79522b, 1);
      gfx.strokeRoundedRect(10, 20, 52, 26, 10);
      gfx.fillStyle(0xbd7a34, 1);
      gfx.fillRect(10, 18, 52, 10);
      gfx.fillStyle(0x8b5a2b, 1);
      [18, 32, 46].forEach((x) => gfx.fillRect(x, 32, 8, 10));
    });
    makeTexture("loc-plaza-marker", 64, 64, (gfx) => {
      gfx.fillStyle(0xd7e1ea, 1);
      gfx.fillCircle(32, 32, 17);
      gfx.lineStyle(3, 0x7890a2, 1);
      gfx.strokeCircle(32, 32, 17);
      gfx.fillStyle(0xe2d7cb, 1);
      gfx.fillCircle(32, 32, 6);
    });
    makeTexture("loc-park-marker", 64, 64, (gfx) => {
      gfx.fillStyle(0x80af69, 1);
      gfx.fillCircle(32, 38, 15);
      gfx.fillStyle(0x668f55, 1);
      gfx.fillCircle(22, 33, 10);
      gfx.fillCircle(42, 31, 11);
      gfx.fillStyle(0x7a5634, 1);
      gfx.fillRect(29, 38, 6, 15);
    });
    this.markerTextureReady = true;
  }

  renderLocationMarkers(layout: any): void {
    Object.entries(layout.locations ?? {}).forEach(([name, location]: [string, WorldLocation], index) => {
      const ownerName = location.owner ?? (location.type === "home" ? name.replace(" Home", "") : undefined);
      const accentColor = this.getLocationAccentColor(name, location);
      const centerX = location.x + location.width / 2;
      const centerY = location.y + location.height / 2;

      if (location.type === "home") {
        this.renderPrefabHouse(centerX, centerY - 4, name, accentColor, index);
      }
      const shortName = location.type === "home" ? name.replace("Farmer", "F").replace(" Home", "") : name;
      const label = this.add.text(centerX, centerY + (location.type === "home" ? 70 : 36), shortName, {
        fontSize: location.type === "home" ? "12px" : "14px",
        color: "#3a2d21",
        fontStyle: "bold",
        backgroundColor: "rgba(247,240,223,0.8)",
        padding: { x: 4, y: 2 },
      });
      label.setOrigin(0.5, 0.5).setDepth(20);
      const sublabelText =
        location.type === "home"
          ? "farmer lot"
          : location.type === "market"
          ? "trade hub"
          : location.type === "plaza"
          ? "meeting point"
          : "rest district";
      const sublabel = this.add.text(centerX, centerY + (location.type === "home" ? 86 : 54), sublabelText, {
        fontSize: "10px",
        color: "#766252",
      });
      sublabel.setOrigin(0.5, 0.5).setDepth(20);
      this.locationLabels.push(label);
      this.locationLabels.push(sublabel);

      if (ownerName && location.type === "home") {
        const ownerBadge = this.add.text(centerX - 42, centerY - 38, ownerName.replace("Farmer", "F"), {
          fontSize: "9px",
          color: "#fff8ec",
          backgroundColor: Phaser.Display.Color.IntegerToColor(accentColor).rgba,
          padding: { x: 4, y: 1 },
        });
        ownerBadge.setOrigin(0, 0.5).setDepth(21);
        this.locationLabels.push(ownerBadge);
        this.renderHomePlotIndicators(ownerName, centerX, centerY + 67);
      }

      if (location.type === "home") {
        this.addCroppedImage("sprout-fences", centerX - 46, centerY + 42, {
          crop: { x: 0, y: 0, width: 16, height: 32 },
          scale: 1.4,
          depth: 18,
        });
        this.addCroppedImage("sprout-fences", centerX + 46, centerY + 42, {
          crop: { x: 16, y: 0, width: 16, height: 32 },
          scale: 1.4,
          depth: 18,
        });
        this.addCroppedImage("sprout-plants", centerX + 38, centerY + 40, {
          crop: { x: 16 * (index % 3), y: 0, width: 16, height: 16 },
          scale: 2.1,
          depth: 23,
        });
      } else if (location.type === "park") {
        [0, 16, 32].forEach((cropX, shrubIndex) => {
          this.addCroppedImage("sprout-biome-things", centerX - 28 + shrubIndex * 26, centerY + 38, {
            crop: { x: cropX, y: 0, width: 16, height: 16 },
            scale: 2.2,
            depth: 19,
          });
        });
      }
    });

    const market = layout.locations?.Market;
    if (market) {
      Object.entries(layout.merchant_stalls ?? {}).forEach(([merchant, stall]: [string, any], idx) => {
        const x = market.x + market.width / 2 - 34 + idx * 22;
        const y = market.y + market.height / 2 + 54;
        const chip = this.add.text(x, y, `M${idx + 1}`, {
          fontSize: "10px",
          color: this.selectedMerchant === merchant ? "#fff8d1" : "#2a1c12",
          backgroundColor: this.selectedMerchant === merchant ? "#9a6a2f" : "#d7bd84",
          padding: { x: 4, y: 2 },
        });
        chip.setOrigin(0.5, 0.5).setDepth(20);
        this.locationLabels.push(chip);
      });
      this.addAnimatedBonfire(market.x + market.width / 2 + 46, market.y + market.height / 2 + 22, 0.7);
    }
  }

  renderPrefabHouse(centerX: number, centerY: number, locationName: string, accentColor: number, index: number): void {
    const ownerName = locationName.replace(" Home", "");
    const houseTexture = this.getHouseTextureForOwner(ownerName, index);
    const decorTexture = this.getHouseDecorTextureForOwner(ownerName);
    const yard = this.add.ellipse(centerX, centerY + 54, 96, 30, 0xd9d2b3, 0.72);
    yard.setDepth(18);
    const plotBase = this.addCroppedImage("sprout-tilled-dirt", centerX - 20, centerY + 46, {
      crop: { x: 0, y: 0, width: 48, height: 32 },
      scale: 1.3,
      depth: 19,
      alpha: 0.85,
    });
    const house = this.add.image(centerX, centerY + 4, houseTexture);
    house.setScale(0.44);
    house.setDepth(20);
    this.environmentSprites.push(house);
    if (decorTexture) {
      const decor = this.add.image(centerX, centerY + 4, decorTexture);
      decor.setScale(0.44);
      decor.setDepth(21);
      this.environmentSprites.push(decor);
    }
    const trim = this.add.rectangle(centerX, centerY + 42, 70, 6, accentColor, 0.82);
    trim.setDepth(22);
    this.environmentSprites.push(yard, trim);
  }

  stampRoadSegment(start: { x: number; y: number }, end: { x: number; y: number }): void {
    const distance = Mathph.Distance.Between(start.x, start.y, end.x, end.y);
    const steps = Math.max(1, Math.ceil(distance / 22));
    for (let step = 0; step <= steps; step++) {
      const t = step / steps;
      const x = Phaser.Math.Linear(start.x, end.x, t);
      const y = Phaser.Math.Linear(start.y, end.y, t);
      this.stampCroppedTextureToWorld("sprout-paths", x, y, {
        crop: { x: 16, y: 16, width: 16, height: 16 },
        scale: 2,
        originX: 0.5,
        originY: 0.5,
      });
    }
  }

  stampCroppedTextureToWorld(
    texture: string,
    x: number,
    y: number,
    options: {
      crop: { x: number; y: number; width: number; height: number };
      scale?: number;
      originX?: number;
      originY?: number;
      alpha?: number;
      tint?: number;
    }
  ): void {
    const sprite = this.make.image({
      x,
      y,
      key: texture,
      add: false,
    });
    sprite.setOrigin(options.originX ?? 0.5, options.originY ?? 0.5);
    sprite.setCrop(options.crop.x, options.crop.y, options.crop.width, options.crop.height);
    sprite.setDisplaySize(options.crop.width * (options.scale ?? 1), options.crop.height * (options.scale ?? 1));
    if (typeof options.alpha === "number") {
      sprite.setAlpha(options.alpha);
    }
    if (typeof options.tint === "number") {
      sprite.setTint(options.tint);
    }
    this.worldTexture.draw(sprite);
    sprite.destroy();
  }

  getHouseTextureForOwner(ownerName: string, index: number): string {
    const profile = this.worldState?.agent_profiles?.[ownerName];
    const style = String(profile?.decoration_style ?? profile?.aesthetic_preference ?? "").toLowerCase();
    if (style.includes("antique")) return "house-brown";
    if (style.includes("market")) return "house-yellow";
    if (style.includes("cottage")) return "house-pink";
    if (style.includes("rustic")) return "house-green";
    if (style.includes("minimal")) return "house-white";
    if (style.includes("study")) return "house-blue";
    return ["house-blue", "house-brown", "house-green", "house-pink", "house-white", "house-yellow"][index % 6];
  }

  getHouseDecorTextureForOwner(ownerName: string): string | null {
    const profile = this.worldState?.agent_profiles?.[ownerName];
    const style = String(profile?.decoration_style ?? profile?.aesthetic_preference ?? "").toLowerCase();
    if (style.includes("plant") || style.includes("sunlit")) return "house-decor-plant-porch";
    if (style.includes("antique")) return "house-decor-vines";
    if (style.includes("spooky")) return "house-decor-spooky";
    return null;
  }

  addCroppedImage(
    texture: string,
    x: number,
    y: number,
    options: {
      crop: { x: number; y: number; width: number; height: number };
      scale?: number;
      depth?: number;
      alpha?: number;
      tint?: number;
      originX?: number;
      originY?: number;
    }
  ): Phaser.GameObjects.Image {
    const sprite = this.add.image(x, y, texture);
    sprite.setOrigin(options.originX ?? 0.5, options.originY ?? 0.5);
    sprite.setCrop(options.crop.x, options.crop.y, options.crop.width, options.crop.height);
    sprite.setDisplaySize(options.crop.width * (options.scale ?? 1), options.crop.height * (options.scale ?? 1));
    sprite.setDepth(options.depth ?? 8);
    if (typeof options.alpha === "number") {
      sprite.setAlpha(options.alpha);
    }
    if (typeof options.tint === "number") {
      sprite.setTint(options.tint);
    }
    this.environmentSprites.push(sprite);
    return sprite;
  }

  renderHomePlotIndicators(ownerName: string, centerX: number, y: number): void {
    const plots = Object.values(this.worldState?.farm_plots ?? {})
      .filter((plot: any) => plot.owner === ownerName)
      .sort((a: any, b: any) => String(a.id).localeCompare(String(b.id)));
    const indicatorOffset = plots.length > 1 ? 12 : 0;
    plots.slice(0, 2).forEach((plot: any, idx: number) => {
      const x = centerX + (idx === 0 ? -indicatorOffset : indicatorOffset);
      const dot = this.add.circle(x, y, 5, this.getPlotStatusColor(plot), 1);
      dot.setStrokeStyle(2, 0xf6efd9);
      dot.setDepth(21);
      this.environmentSprites.push(dot);
    });
  }

  getPlotStatusColor(plot: any): number {
    if (!plot) return 0xb9ad95;
    switch (plot.status) {
      case "tilled":
        return 0x9f744d;
      case "planted":
        return 0xd9b85f;
      case "sprout":
        return 0x6daa5b;
      case "mature":
        return 0x2f7d3f;
      default:
        return 0xcbbca2;
    }
  }

  getLocationAccentColor(name: string, location: WorldLocation): number {
    if (location.type === "market") return 0xad7a3b;
    if (location.type === "plaza") return 0x7c92a3;
    if (location.type === "park") return 0x658657;
    const ownerName = location.owner ?? name.replace(" Home", "");
    const profile = this.worldState?.agent_profiles?.[ownerName];
    const style = String(profile?.decoration_style ?? profile?.aesthetic_preference ?? "").toLowerCase();
    if (style.includes("antique")) return 0x9a6d53;
    if (style.includes("market")) return 0xbf8541;
    if (style.includes("cottage")) return 0x7c9b63;
    if (style.includes("rustic")) return 0x8f744c;
    if (style.includes("minimal")) return 0x7d8b8e;
    if (style.includes("study")) return 0x6e739a;
    return 0x8b6b49;
  }

  stampTexture(
    texture: string,
    x: number,
    y: number,
    options: {
      frame?: number;
      scale?: number;
      originX?: number;
      originY?: number;
    } = {}
  ): void {
    const sprite = this.make.image({
      x,
      y,
      key: texture,
      frame: options.frame,
      add: false,
    });
    sprite.setOrigin(options.originX ?? 0.5, options.originY ?? 1);
    sprite.setScale(options.scale ?? 1);
    this.worldTexture.draw(sprite);
    sprite.destroy();
  }

  renderPixelCrawlerDressing(layout: any): void {
    this.placeBiomeTrees(layout);
    this.placeHomeGardenProps(layout);
    this.placeMarketProps(layout);
    this.placeCivicProps(layout);
  }

  addDecorSprite(
    texture: string,
    x: number,
    y: number,
    options: {
      frame?: number;
      scale?: number;
      depth?: number;
      alpha?: number;
      originX?: number;
      originY?: number;
    } = {}
  ): Phaser.GameObjects.Image {
    const sprite = this.add.image(x, y, texture, options.frame);
    sprite.setOrigin(options.originX ?? 0.5, options.originY ?? 1);
    sprite.setScale(options.scale ?? 1);
    sprite.setDepth(options.depth ?? 8);
    if (typeof options.alpha === "number") {
      sprite.setAlpha(options.alpha);
    }
    this.environmentSprites.push(sprite);
    return sprite;
  }

  addAnimatedBonfire(x: number, y: number, scale: number = 1): void {
    const key = "pc-bonfire-loop";
    if (!this.anims.exists(key)) {
      this.anims.create({
        key,
        frames: this.anims.generateFrameNumbers("pc-bonfire", { start: 0, end: 5 }),
        frameRate: 8,
        repeat: -1,
      });
    }
    const sprite = this.add.sprite(x, y, "pc-bonfire", 0);
    sprite.setOrigin(0.5, 1);
    sprite.setScale(scale);
    sprite.setDepth(12);
    sprite.play(key);
    this.environmentSprites.push(sprite);
  }

  placeBiomeTrees(layout: any): void {
    const forestZones = (layout.biomes ?? []).filter((zone: WorldZone) => zone.type === "forest");
    forestZones.forEach((zone: WorldZone, zoneIndex: number) => {
      const treeFrames = [51, 54, 55, 56];
      const placements = [
        [0.2, 0.42, 3.2],
        [0.52, 0.26, 2.8],
        [0.78, 0.58, 3.1],
        [0.34, 0.78, 2.7],
      ];
      placements.forEach(([rx, ry, scale], idx) => {
        const frame = treeFrames[(zoneIndex + idx) % treeFrames.length];
        this.addDecorSprite(
          "pc-vegetation",
          zone.x + zone.width * rx,
          zone.y + zone.height * ry,
          { frame, scale, depth: 6 + idx }
        );
      });
    });

    const park = layout.locations?.Park;
    if (park) {
      [
        [55, park.x + 42, park.y + park.height - 10, 3.2],
        [54, park.x + park.width - 42, park.y + park.height - 8, 3.0],
        [51, park.x + park.width * 0.5, park.y + 76, 2.8],
      ].forEach(([frame, x, y, scale]) => {
        this.addDecorSprite("pc-vegetation", Number(x), Number(y), {
          frame: Number(frame),
          scale: Number(scale),
          depth: 10,
        });
      });
      [
        [25, park.x + 70, park.y + park.height - 16],
        [26, park.x + 110, park.y + park.height - 18],
        [28, park.x + park.width - 116, park.y + park.height - 20],
        [29, park.x + park.width - 72, park.y + park.height - 18],
      ].forEach(([frame, x, y]) => {
        this.addDecorSprite(
          "pc-vegetation",
          Number(x),
          Number(y),
          { frame: Number(frame), scale: 2, depth: 11 }
        );
      });
    }
  }

  placeHomeGardenProps(layout: any): void {
    const crateFrames = [20, 21, 30, 31];
    const shrubFrames = [25, 26, 28, 29];
    Object.entries(layout.locations ?? {}).forEach(([name, location]: [string, WorldLocation], index) => {
      if (location.type !== "home") return;
      const leftX = location.x + 28;
      const rightX = location.x + location.width - 30;
      const bottomY = location.y + location.height + 10;
      this.addDecorSprite("pc-farm", leftX, bottomY, {
        frame: crateFrames[index % crateFrames.length],
        scale: 2,
        depth: 12,
      });
      this.addDecorSprite("pc-vegetation", rightX, bottomY - 2, {
        frame: shrubFrames[index % shrubFrames.length],
        scale: 2,
        depth: 12,
      });
    });
  }

  placeMarketProps(layout: any): void {
    const market = layout.locations?.Market;
    if (!market) return;
    [98, 99, 100, 101].forEach((frame, idx) => {
      this.addDecorSprite(
        "pc-furniture",
        market.x + 48 + idx * 38,
        market.y + 48,
        { frame, scale: 2, depth: 13 }
      );
    });
    [150, 151, 152].forEach((frame, idx) => {
      this.addDecorSprite(
        "pc-furniture",
        market.x + 56 + idx * 44,
        market.y + market.height - 18,
        { frame, scale: 2, depth: 13 }
      );
    });
    [50, 51].forEach((frame, idx) => {
      this.addDecorSprite("pc-furniture", market.x + 34 + idx * 24, market.y + 34, {
        frame,
        scale: 2,
        depth: 13,
      });
    });
    this.addAnimatedBonfire(market.x + market.width - 52, market.y + market.height - 12, 0.95);
  }

  placeCivicProps(layout: any): void {
    const plaza = layout.locations?.Plaza;
    if (plaza) {
      [
        ["pc-furniture", 50, plaza.x + 34, plaza.y + plaza.height - 18, 2],
        ["pc-furniture", 51, plaza.x + 58, plaza.y + plaza.height - 18, 2],
        ["pc-furniture", 150, plaza.x + plaza.width * 0.5 - 14, plaza.y + plaza.height - 18, 2],
        ["pc-furniture", 151, plaza.x + plaza.width * 0.5 + 14, plaza.y + plaza.height - 18, 2],
        ["pc-vegetation", 25, plaza.x + plaza.width - 30, plaza.y + plaza.height - 16, 2],
      ].forEach(([texture, frame, x, y, scale]) => {
        this.addDecorSprite(String(texture), Number(x), Number(y), {
          frame: Number(frame),
          scale: Number(scale),
          depth: 12,
        });
      });
    }

    const market = layout.locations?.Market;
    if (market) {
      this.addDecorSprite("pc-vegetation", market.x - 18, market.y + market.height - 12, {
        frame: 52,
        scale: 2,
        depth: 12,
      });
      this.addDecorSprite("pc-vegetation", market.x + market.width + 18, market.y + market.height - 10, {
        frame: 56,
        scale: 2,
        depth: 12,
      });
    }
  }

  syncAgentsToWorld(): void {
    if (!this.worldState?.locations) return;
    const locations = this.worldState.locations;
    this.agentOrder.forEach((name) => {
      const locationName = locations[name];
      if (!locationName) return;
      let npc = this.visibleNpcByName.get(name);
      const point = this.getWorldPointForLocation(locationName, name);
      const spriteFrame = this.getSpriteFrameForAgent(name);
      if (!npc) {
        npc = new NPC(this, null, point.x, point.y, name, this.agentOrder.indexOf(name), spriteFrame);
        this.npcGroup.add(npc);
        this.visibleNpcByName.set(name, npc);
      } else if (!npc.isMoving()) {
        const distance = Mathph.Distance.Between(npc.x, npc.y, point.x, point.y);
        if (distance > 120) {
          npc.setPosition(point.x, point.y);
        }
      }
      npc.setAppearanceFrame(spriteFrame);
    });

    if (this.player.x < 100 && this.player.y < 100) {
      const plazaPoint = this.getWorldPointForLocation("Plaza", "Brendan");
      this.player.setPosition(plazaPoint.x, plazaPoint.y);
    }
  }

  getSpriteFrameForAgent(agentName: string): number {
    const profile = this.worldState?.agent_profiles?.[agentName];
    if (profile && typeof profile.sprite_frame === "number") {
      return profile.sprite_frame;
    }
    return this.hashString(agentName) % 100;
  }

  renderPanels(): void {
    const locationsCount = Object.keys(this.worldState.world_layout?.locations ?? {}).length;
    const mayor = this.worldState.mayor || "none";
    const lastAction = this.worldState.action_logs?.[this.worldState.action_logs.length - 1];
    this.villageStatusText.setText(
      `World view follows backend state. Day ${this.worldState.day_number}/${this.worldState.day_limit} • mayor ${mayor} • ${this.agentOrder.length} agents • ${locationsCount} locations.${lastAction ? ` Last: ${lastAction.sender} ${lastAction.action}.` : ""}`
    );
  }

  showNewActionBubbles(): void {
    const actionLogs = this.worldState?.action_logs ?? [];
    if (actionLogs.length === 0) {
      return;
    }
    const unseen = actionLogs.slice(this.seenActionLogCount);
    this.seenActionLogCount = actionLogs.length;
    unseen.slice(-8).forEach((entry: any) => {
      const npc = this.visibleNpcByName.get(entry.sender);
      if (!npc) {
        return;
      }
      const summary = String(entry.summary || `[${entry.action}]`);
      const shortText = summary.length > 44 ? `${summary.slice(0, 41)}...` : summary;
      npc.setTextBox(shortText);
      this.time.delayedCall(3200, () => {
        npc.destroyTextBox();
      });
    });
  }

  getWorldPointForLocation(locationName: string, agentName: string): { x: number; y: number } {
    const location = this.worldState.world_layout.locations[locationName] as WorldLocation;
    if (!location) {
      return { x: 1500, y: 900 };
    }
    const hash = this.hashString(agentName);
    const offsetX = 16 + (hash % Math.max(20, location.width - 32));
    const offsetY = 18 + (Math.floor(hash / 17) % Math.max(20, location.height - 36));
    return {
      x: location.x + offsetX,
      y: location.y + offsetY,
    };
  }

  hashString(value: string): number {
    let hash = 0;
    for (let i = 0; i < value.length; i++) {
      hash = (hash * 31 + value.charCodeAt(i)) % 100000;
    }
    return hash;
  }

  applyAgentResponse(item: any): void {
    const sender = item.sender;
    const npc = this.visibleNpcByName.get(sender);
    if (!npc || item.content === "") return;
    const content = JSON.parse(item.content);
    if (content.action === "MoveTo") {
      const route = this.getTravelRoute(sender, content.to);
      npc.moveAlongRoute(route, undefined, content.to);
      return;
    }
    if (content.action === "Speak") {
      const listener = this.visibleNpcByName.get(content.to);
      if (listener) {
        const speakPoint = {
          x: listener.x - 24,
          y: listener.y,
        };
        const direction = listener.x < npc.x ? DIRECTION.LEFT : DIRECTION.RIGHT;
        npc.moveAlongRoute([{ x: speakPoint.x, y: speakPoint.y }], direction, undefined);
      }
      npc.setTextBox(content.text);
      return;
    }
    npc.setTextBox(`[${content.action}]`);
  }

  formatInventory(inventory: Record<string, number> | undefined): string {
    if (!inventory || Object.keys(inventory).length === 0) return "empty";
    return Object.entries(inventory)
      .map(([item, quantity]) => `${item}x${quantity}`)
      .join(", ");
  }

  getPlotSummaryForFarmer(farmer: string, plots: Record<string, any>): string {
    return Object.values(plots)
      .filter((plot: any) => plot.owner === farmer)
      .map(
        (plot: any) =>
          `${plot.id.endsWith("_1") ? "1" : "2"}:${plot.status}${
            plot.crop ? "-" + plot.crop : ""
          }`
      )
      .join(" ");
  }

  openHouseScene(farmer: string): void {
    if (!this.worldState || !this.worldState.houses?.[farmer]) return;
    const houseLocation = this.worldState.houses[farmer].location;
    const presentAgents = Object.entries(this.worldState.locations ?? {})
      .filter(([, location]) => location === houseLocation)
      .map(([agent]) => agent);
    const plots = Object.values(this.worldState.farm_plots ?? {}).filter(
      (plot: any) => plot.owner === farmer
    ) as Array<{ id: string; status: string; crop: string }>;
    this.scene.pause();
    this.scene.launch("house-scene", {
      farmer,
      house: this.worldState.houses[farmer],
      plots,
      balance: this.worldState.balances?.[farmer] ?? 0,
      inventory: this.worldState.inventories?.[farmer] ?? {},
      location:
        this.worldState.locations?.[farmer] ??
        this.worldState.houses[farmer].location,
      presentAgents,
      portraitKey: this.worldState.agent_profiles?.[farmer]?.portrait_key,
      spriteFrame: this.worldState.agent_profiles?.[farmer]?.sprite_frame,
    });
  }

  disableKeyboard(): void {
    this.input.keyboard!.manager.enabled = false;
  }

  enableKeyboard(): void {
    this.input.keyboard!.manager.enabled = true;
  }

  createInputBox(npc: Physics.Arcade.Sprite) {
    this.disableKeyboard();
    const upperLeftCorner = this.cameras.main.getWorldPoint(
      this.cameras.main.width * 0.12,
      this.cameras.main.height * 0.68
    );
    const x = upperLeftCorner.x;
    const y = upperLeftCorner.y;
    const width = this.cameras.main.width;
    const height = this.cameras.main.height;
    const scale = this.cameras.main.zoom;

    const inputText = this.rexUI.add
      .inputText({
        x: x,
        y: y,
        width: width * 0.64,
        height: height * 0.22,
        type: "textarea",
        text: "",
        color: "#ffffff",
        border: 2,
        backgroundColor: "#" + COLOR_DARK.toString(16),
        borderColor: "#" + COLOR_LIGHT.toString(16),
      })
      .setOrigin(0)
      .setScale(1 / scale, 1 / scale)
      .setFocus()
      .setAlpha(0.9);

    const submitBtn = this.rexUI.add
      .label({
        x: x,
        y: y + inputText.height / scale + 8,
        background: this.rexUI.add
          .roundRectangle(0, 0, 2, 2, 20, COLOR_PRIMARY)
          .setStrokeStyle(2, COLOR_LIGHT),
        text: this.add.text(0, 0, "Submit"),
        space: { left: 10, right: 10, top: 10, bottom: 10 },
      })
      .setOrigin(0)
      .setScale(1 / scale, 1 / scale)
      .layout();

    const cancelBtn = this.rexUI.add
      .label({
        x: x + submitBtn.width / scale + 8,
        y: y + inputText.height / scale + 8,
        background: this.rexUI.add
          .roundRectangle(0, 0, 2, 2, 20, COLOR_PRIMARY)
          .setStrokeStyle(2, COLOR_LIGHT),
        text: this.add.text(0, 0, "Cancel"),
        space: { left: 10, right: 10, top: 10, bottom: 10 },
      })
      .setOrigin(0)
      .setScale(1 / scale, 1 / scale)
      .layout();

    submitBtn.onClick((click: Click, gameObject: Phaser.GameObjects.GameObject) => {
      const text = inputText.text;
      inputText.destroy();
      gameObject.destroy();
      cancelBtn.destroy();
      this.submitPrompt(text, npc);
    });

    cancelBtn.onClick((click: Click, gameObject: Phaser.GameObjects.GameObject) => {
      inputText.destroy();
      gameObject.destroy();
      submitBtn.destroy();
      this.enableKeyboard();
    });
  }

  submitPrompt(prompt: string, npc: Physics.Arcade.Sprite) {
    let waitingBox = this.createTextBox().start("Waiting for the response...", 200);
    const timer = this.time.addEvent({
      delay: 5000,
      callback: () => {
        waitingBox.destroy();
        waitingBox = this.createTextBox().start("Waiting for the response...", 200);
      },
      loop: true,
    });

    fetch("http://127.0.0.1:10002/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: JSON.stringify({
        content: prompt,
        sender: "Brendan",
        receiver_id: (npc as NPC).id,
        receiver: (npc as NPC).name,
      }),
    }).then((response) => {
      response.json().then((data) => {
        timer.destroy();
        waitingBox.destroy();
        const content = JSON.parse(data.content);
        const responseBox = this.createTextBox()
          .start(content.text, 25)
          .on("complete", () => {
            this.enableKeyboard();
            this.input.keyboard!.on("keydown", () => {
              responseBox.destroy();
              this.input.keyboard!.off("keydown");
              (npc as NPC).setTalking(false);
            });
          });
      });
    });
  }

  createTextBox(): TextBox {
    const upperLeftCorner = this.cameras.main.getWorldPoint(
      this.cameras.main.width * 0.08,
      this.cameras.main.height * 0.78
    );
    const x = upperLeftCorner.x;
    const y = upperLeftCorner.y;
    const width = this.cameras.main.width * 0.72;
    const height = this.cameras.main.height * 0.14;
    return this.rexUI.add
      .textBox({
        x,
        y,
        background: this.rexUI.add.roundRectangle(0, 0, 2, 2, 20, COLOR_PRIMARY),
        text: this.add
          .text(0, 0, "", {
            fixedWidth: width,
            wordWrap: { width },
          })
          .setFixedSize(width, height),
        space: { left: 20, right: 20, top: 20, bottom: 20, text: 10 },
      })
      .setScale(0.35, 0.35)
      .setOrigin(0)
      .setDepth(Number.MAX_SAFE_INTEGER)
      .layout();
  }

  constrainPlayerToWorld(): void {
    if (!this.isBlocked(this.player.x, this.player.y)) {
      return;
    }
    this.player.setPosition(
      this.previousPlayerPosition.x,
      this.previousPlayerPosition.y
    );
    this.player.body.stop();
  }

  generateBiomeZones(layout: any): WorldZone[] {
    return (layout.biomes ?? []) as WorldZone[];
  }

  isBlocked(x: number, y: number): boolean {
    return this.worldZones.some((zone) => {
      if (zone.blocked === false) return false;
      if (zone.shape === "ellipse" || zone.type === "forest") {
        const cx = zone.x + zone.width / 2;
        const cy = zone.y + zone.height / 2;
        const nx = (x - cx) / (zone.width / 2);
        const ny = (y - cy) / (zone.height / 2);
        return nx * nx + ny * ny <= 1;
      }
      return (
        x >= zone.x &&
        x <= zone.x + zone.width &&
        y >= zone.y &&
        y <= zone.y + zone.height
      );
    });
  }

  getTravelRoute(
    sender: string,
    destinationLocation: string
  ): Array<{ x: number; y: number }> {
    const currentLocation = this.worldState.locations?.[sender];
    const destinationPoint = this.getWorldPointForLocation(destinationLocation, sender);
    if (!currentLocation || currentLocation === destinationLocation) {
      return [destinationPoint];
    }

    const route: Array<{ x: number; y: number }> = [];
    const currentGate = this.getRoadGate(currentLocation);
    const marketGate = this.getRoadNode("market_center");
    const destinationGate = this.getRoadGate(destinationLocation);
    const currentPoint = this.getWorldPointForLocation(currentLocation, sender);

    this.appendOrthogonalPath(route, currentPoint, currentGate);
    this.appendOrthogonalPath(route, currentGate, marketGate);
    this.appendOrthogonalPath(route, marketGate, destinationGate);
    this.appendOrthogonalPath(route, destinationGate, destinationPoint);
    return this.compactRoute(route);
  }

  getRoadNode(nodeName: string): { x: number; y: number } {
    const node = this.worldState?.world_layout?.road_nodes?.[nodeName];
    if (node) return { x: node.x, y: node.y };
    return { x: 1600, y: 990 };
  }

  getRoadGate(locationName: string): { x: number; y: number } {
    if (locationName.endsWith(" Home")) {
      const owner = locationName.replace(" Home", "");
      return this.getRoadNode(`${owner}_gate`);
    }
    if (locationName === "Market") return this.getRoadNode("market_center");
    if (locationName === "Plaza") return this.getRoadNode("plaza_gate");
    if (locationName === "Park") return this.getRoadNode("park_gate");
    return this.getRoadNode("market_center");
  }

  appendOrthogonalPath(
    route: Array<{ x: number; y: number }>,
    from: { x: number; y: number },
    to: { x: number; y: number }
  ): void {
    if (route.length === 0) {
      route.push({ x: from.x, y: from.y });
    }
    if (from.x !== to.x) {
      route.push({ x: to.x, y: from.y });
    }
    if (from.y !== to.y || from.x !== to.x) {
      route.push({ x: to.x, y: to.y });
    }
  }

  compactRoute(points: Array<{ x: number; y: number }>): Array<{ x: number; y: number }> {
    const compacted: Array<{ x: number; y: number }> = [];
    points.forEach((point) => {
      const previous = compacted[compacted.length - 1];
      if (!previous || previous.x !== point.x || previous.y !== point.y) {
        compacted.push(point);
      }
    });
    return compacted.slice(1);
  }
}

function getNearbyNPC(
  player: Physics.Arcade.Sprite,
  npcGroup: GameObjects.Group
): [Physics.Arcade.Sprite | null, number] {
  let nearbyObject: Physics.Arcade.Sprite | null = null;
  const nearbyDistance = 1.15 * Math.max(player.width, player.height);
  let direction = 0;

  npcGroup.getChildren().forEach((object) => {
    const _object = object as Physics.Arcade.Sprite;
    const distance = Mathph.Distance.Between(
      player.x,
      player.y,
      _object.x,
      _object.y
    );
    if (distance <= nearbyDistance) {
      nearbyObject = _object;
      const xRatio = (player.x - _object.x) / _object.width;
      const yRatio = (player.y - _object.y) / _object.height;
      if (Math.abs(xRatio) > Math.abs(yRatio)) {
        direction = xRatio > 0 ? DIRECTION.RIGHT : DIRECTION.LEFT;
      } else {
        direction = yRatio > 0 ? DIRECTION.DOWN : DIRECTION.UP;
      }
    }
  });

  return [nearbyObject, direction];
}
