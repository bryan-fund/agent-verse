import { Scene } from "phaser";

type HouseSceneData = {
  farmer: string;
  house: {
    style_preference: string;
    layout_code: string;
    decorations: Array<{ item: string; x: number; y: number }>;
    pending_critiques: Array<{ from: string; text: string; trust: number }>;
  };
  plots: Array<{ id: string; status: string; crop: string }>;
  balance: number;
  inventory: Record<string, number>;
  location: string;
  presentAgents: string[];
  portraitKey?: string;
  spriteFrame?: number;
};

type GridCell = {
  rect: Phaser.GameObjects.Rectangle;
  label: Phaser.GameObjects.Text;
  x: number;
  y: number;
  code: string;
};

const TILE_SIZE = 44;
const GRID_ORIGIN_X = 80;
const GRID_ORIGIN_Y = 120;
const DECORATION_CODES: Record<string, string> = {
  chair: "C",
  rug: "R",
  lamp: "L",
  plant_pot: "P",
  statue: "S",
  bookshelf: "B",
  table: "T",
};

const CELL_COLORS: Record<string, number> = {
  ".": 0xe8dcc7,
  D: 0x845a32,
  W: 0xa9d6f5,
  B: 0x6f4e37,
  T: 0xc28f5c,
  X: 0x575757,
  C: 0x9a6b3f,
  R: 0xb45f7d,
  L: 0xffdd88,
  P: 0x4f8f5e,
  S: 0x9d9d9d,
};

const CELL_LABELS: Record<string, string> = {
  D: "Door",
  W: "Window",
  B: "Bed",
  T: "Table",
  X: "Storage",
  C: "Chair",
  R: "Rug",
  L: "Lamp",
  P: "Plant",
  S: "Statue",
};

export class HouseScene extends Scene {
  private sceneData!: HouseSceneData;
  private closeHint!: Phaser.GameObjects.Text;
  private commandHint!: Phaser.GameObjects.Text;
  private selectionHint!: Phaser.GameObjects.Text;
  private commitButton!: Phaser.GameObjects.Text;
  private commitStatus!: Phaser.GameObjects.Text;
  private plotActionStatus!: Phaser.GameObjects.Text;
  private decorationText!: Phaser.GameObjects.Text;
  private inventoryText!: Phaser.GameObjects.Text;
  private layoutRows: string[] = [];
  private gridCells: GridCell[] = [];
  private previewObjects: Phaser.GameObjects.GameObject[] = [];
  private decorationButtons: Phaser.GameObjects.Text[] = [];
  private selectedDecoration: string | null = null;
  private previewPlacement: { item: string; x: number; y: number } | null = null;
  private previewDecorations: Array<{ item: string; x: number; y: number }> = [];
  private houseLocation!: string;

  constructor() {
    super("house-scene");
  }

  create(data: HouseSceneData): void {
    this.sceneData = data;
    this.houseLocation = `${data.farmer} Home`;
    this.previewDecorations = [...data.house.decorations];
    this.layoutRows = data.house.layout_code.split(" / ");
    const width = this.scale.width;
    const height = this.scale.height;

    this.add
      .rectangle(0, 0, width, height, 0x0f0b0a, 0.94)
      .setOrigin(0, 0)
      .setScrollFactor(0);

    this.add.text(40, 24, `${data.farmer} Home`, {
      fontSize: "24px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    this.add.text(
      40,
      58,
      `Style: ${data.house.style_preference} | Balance: ${data.balance} | At: ${data.location}`,
      {
        fontSize: "14px",
        color: "#d8ccb7",
      }
    );
    if (data.portraitKey && this.textures.exists(`portrait-${data.portraitKey}`)) {
      this.add
        .image(760, 96, `portrait-${data.portraitKey}`)
        .setScale(1.4)
        .setOrigin(0.5, 0);
    } else if (typeof data.spriteFrame === "number") {
      this.add
        .sprite(760, 100, "trait-characters", data.spriteFrame)
        .setScale(3)
        .setOrigin(0.5, 0);
    }

    this.selectionHint = this.add.text(
      40,
      86,
      "Select a decoration item, then click an empty tile to preview placement.",
      {
        fontSize: "14px",
        color: "#d8ccb7",
      }
    );

    this.renderGrid();
    this.renderLegend();
    this.renderDetails();
    this.renderDecorationChooser();
    this.renderPreviewCommand();
    this.renderCommitControls();
    this.renderActionControls();

    this.closeHint = this.add.text(width - 210, 26, "Esc or click backdrop to close", {
      fontSize: "14px",
      color: "#d8ccb7",
    });

    this.input.keyboard?.once("keydown-ESC", () => this.closeHouse());
    this.input.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      if (pointer.x < 40 || pointer.x > width - 40 || pointer.y < 24 || pointer.y > height - 24) {
        this.closeHouse();
      }
    });
  }

  renderGrid(): void {
    this.gridCells = [];
    this.layoutRows.forEach((row, rowIndex) => {
      row.split("").forEach((cell, colIndex) => {
        const x = GRID_ORIGIN_X + colIndex * TILE_SIZE;
        const y = GRID_ORIGIN_Y + rowIndex * TILE_SIZE;
        const rect = this.add
          .rectangle(x, y, TILE_SIZE - 2, TILE_SIZE - 2, CELL_COLORS[cell] ?? 0xd9d9d9)
          .setOrigin(0, 0)
          .setStrokeStyle(2, 0x2d201a)
          .setInteractive({ useHandCursor: cell === "." });
        const label = this.add.text(x + 6, y + 11, cell === "." ? "" : cell, {
          fontSize: "16px",
          color: cell === "L" ? "#3b2400" : "#fdf7ee",
          fontStyle: "bold",
        });
        const gridCell = { rect, label, x: colIndex, y: rowIndex, code: cell };
        this.gridCells.push(gridCell);

        rect.on("pointerover", () => {
          if (this.selectedDecoration && gridCell.code === ".") {
            rect.setStrokeStyle(3, 0xa6d96a);
          }
        });
        rect.on("pointerout", () => {
          rect.setStrokeStyle(2, 0x2d201a);
        });
        rect.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
          pointer.event.stopPropagation();
          if (!this.selectedDecoration || gridCell.code !== ".") return;
          this.previewPlacement = {
            item: this.selectedDecoration,
            x: gridCell.x,
            y: gridCell.y,
          };
          this.renderPlacementPreview();
          this.renderPreviewCommand();
        });
      });
    });
  }

  renderPlacementPreview(): void {
    this.previewObjects.forEach((object) => object.destroy());
    this.previewObjects = [];
    if (!this.previewPlacement) return;

    const { item, x, y } = this.previewPlacement;
    const code = DECORATION_CODES[item] ?? "?";
    const previewX = GRID_ORIGIN_X + x * TILE_SIZE;
    const previewY = GRID_ORIGIN_Y + y * TILE_SIZE;
    const previewRect = this.add
      .rectangle(previewX, previewY, TILE_SIZE - 6, TILE_SIZE - 6, 0xffffff, 0.2)
      .setOrigin(0, 0)
      .setStrokeStyle(3, 0xf8f0a1);
    const previewLabel = this.add.text(previewX + 8, previewY + 12, code, {
      fontSize: "16px",
      color: "#fff4d0",
      fontStyle: "bold",
    });
    this.previewObjects.push(previewRect);
    this.previewObjects.push(previewLabel);
  }

  renderLegend(): void {
    const entries = Object.entries(CELL_LABELS);
    this.add.text(360, 112, "Legend", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    entries.forEach(([code, label], index) => {
      const y = 148 + index * 28;
      this.add.rectangle(362, y, 20, 20, CELL_COLORS[code]).setOrigin(0, 0);
      this.add.text(390, y + 1, `${code} ${label}`, {
        fontSize: "14px",
        color: "#e7dccd",
      });
    });
  }

  renderDetails(): void {
    const data = this.sceneData;
    const plotText =
      data.plots.length === 0
        ? "none"
        : data.plots
            .map((plot) => `${plot.id}: ${plot.status}${plot.crop ? " " + plot.crop : ""}`)
            .join("\n");
    const critiqueText =
      data.house.pending_critiques.length === 0
        ? "No critiques yet."
        : data.house.pending_critiques
            .slice(-4)
            .map((entry) => `${entry.from} (${entry.trust}): ${entry.text}`)
            .join("\n");

    this.add.text(40, 370, "Decorations", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    this.decorationText = this.add.text(40, 402, "", {
      fontSize: "14px",
      color: "#e7dccd",
      wordWrap: { width: 280 },
    });

    this.add.text(360, 370, "Plots", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    this.add.text(360, 402, plotText, {
      fontSize: "14px",
      color: "#e7dccd",
      wordWrap: { width: 260 },
    });

    this.add.text(40, 510, "Inventory", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    this.inventoryText = this.add.text(40, 542, "", {
      fontSize: "14px",
      color: "#e7dccd",
      wordWrap: { width: 580 },
    });

    this.add.text(40, 606, "Recent critiques", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });
    this.add.text(40, 638, critiqueText, {
      fontSize: "14px",
      color: "#e7dccd",
      wordWrap: { width: 720 },
    });

    this.refreshDecorationText();
    this.refreshInventoryText();
  }

  renderDecorationChooser(): void {
    const decorationInventory = Object.entries(this.sceneData.inventory).filter(
      ([item, quantity]) => quantity > 0 && item in DECORATION_CODES
    );

    this.add.text(40, 690, "Preview decoration placement", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });

    if (decorationInventory.length === 0) {
      this.add.text(40, 722, "No decoration items in inventory.", {
        fontSize: "14px",
        color: "#d8ccb7",
      });
      return;
    }

    decorationInventory.forEach(([item, quantity], index) => {
      const x = 40 + (index % 4) * 130;
      const y = 722 + Math.floor(index / 4) * 34;
      const button = this.add
        .text(x, y, `${item} x${quantity}`, {
          fontSize: "14px",
          color: "#f5f1e8",
          backgroundColor: "#6b3f22",
          padding: { x: 6, y: 4 },
        })
        .setInteractive({ useHandCursor: true });
      button.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
        pointer.event.stopPropagation();
        this.selectedDecoration = item;
        this.decorationButtons.forEach((entry) =>
          entry.setStyle({ backgroundColor: "#6b3f22" })
        );
        button.setStyle({ backgroundColor: "#8d6f1f" });
        this.selectionHint.setText(
          `Selected ${item}. Click an empty tile to preview. Press Enter to accept locally, or Commit to backend.`
        );
      });
      this.decorationButtons.push(button);
    });

    this.input.keyboard?.on("keydown-ENTER", () => {
      this.commitPreviewPlacement();
    });
  }

  renderCommitControls(): void {
    this.commitButton = this.add
      .text(620, 722, "Commit To Backend", {
        fontSize: "16px",
        color: "#f5f1e8",
        backgroundColor: "#2f6b3f",
        padding: { x: 10, y: 6 },
      })
      .setInteractive({ useHandCursor: true });
    this.commitButton.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      pointer.event.stopPropagation();
      this.commitPreviewToBackend();
    });

    this.commitStatus = this.add.text(620, 760, "", {
      fontSize: "13px",
      color: "#d8ccb7",
      wordWrap: { width: 220 },
    });
  }

  renderActionControls(): void {
    this.add.text(620, 402, "House Actions", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });

    const critiqueButton = this.add
      .text(620, 436, "Submit Critique", {
        fontSize: "15px",
        color: "#f5f1e8",
        backgroundColor: "#6b3f22",
        padding: { x: 8, y: 5 },
      })
      .setInteractive({ useHandCursor: true });
    critiqueButton.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      pointer.event.stopPropagation();
      this.submitCritique();
    });

    this.add.text(620, 480, "Plot Actions", {
      fontSize: "18px",
      color: "#f5f1e8",
      fontStyle: "bold",
    });

    this.sceneData.plots.forEach((plot, index) => {
      const y = 514 + index * 62;
      const ownerAtHome = this.sceneData.location === this.houseLocation;
      this.add.text(620, y, `${plot.id}: ${plot.status}${plot.crop ? " " + plot.crop : ""}`, {
        fontSize: "13px",
        color: "#e7dccd",
      });
      this.createPlotButton("Toil", 620, y + 22, () =>
        this.commitAgentAction(this.sceneData.farmer, {
          action: "ToilSoil",
          plot: plot.id,
        })
      , ownerAtHome);
      this.createPlotButton("Plant", 680, y + 22, () => this.submitPlant(plot.id), ownerAtHome);
      this.createPlotButton("Water", 744, y + 22, () =>
        this.commitAgentAction(this.sceneData.farmer, {
          action: "Water",
          plot: plot.id,
        })
      , ownerAtHome);
      this.createPlotButton("Harvest", 812, y + 22, () =>
        this.commitAgentAction(this.sceneData.farmer, {
          action: "Harvest",
          plot: plot.id,
        })
      , ownerAtHome);
    });

    this.plotActionStatus = this.add.text(620, 650, "", {
      fontSize: "13px",
      color: "#d8ccb7",
      wordWrap: { width: 240 },
    });
  }

  createPlotButton(
    label: string,
    x: number,
    y: number,
    onClick: () => void,
    enabled: boolean = true
  ): void {
    const button = this.add
      .text(x, y, label, {
        fontSize: "13px",
        color: enabled ? "#f5f1e8" : "#b4ada1",
        backgroundColor: enabled ? "#355c3d" : "#4d4a46",
        padding: { x: 6, y: 4 },
      })
      .setInteractive({ useHandCursor: enabled });
    button.on("pointerdown", (pointer: Phaser.Input.Pointer) => {
      pointer.event.stopPropagation();
      if (!enabled) {
        this.plotActionStatus.setText("That agent is not standing in the correct home tile.");
        return;
      }
      onClick();
    });
  }

  commitPreviewPlacement(): void {
    if (!this.previewPlacement) return;
    this.previewDecorations.push({ ...this.previewPlacement });
    this.layoutRows = this.layoutRows.map((row, rowIndex) => {
      if (rowIndex !== this.previewPlacement!.y) return row;
      const chars = row.split("");
      chars[this.previewPlacement!.x] =
        DECORATION_CODES[this.previewPlacement!.item] ?? "?";
      return chars.join("");
    });
    this.previewPlacement = null;
    this.previewObjects.forEach((object) => object.destroy());
    this.previewObjects = [];
    this.scene.restart({
      ...this.sceneData,
      house: {
        ...this.sceneData.house,
        layout_code: this.layoutRows.join(" / "),
        decorations: this.previewDecorations,
      },
    });
  }

  commitPreviewToBackend(): void {
    if (!this.previewPlacement) {
      this.commitStatus.setText("Select a decoration item and preview a tile first.");
      return;
    }
    if (this.sceneData.location !== this.houseLocation) {
      this.commitStatus.setText("Decoration requires the homeowner to be in their own house tile.");
      return;
    }

    this.commitStatus.setText("Committing...");
    this.commitAgentAction(
      this.sceneData.farmer,
      {
        action: "DecorateHome",
        item: this.previewPlacement.item,
        x: this.previewPlacement.x,
        y: this.previewPlacement.y,
      },
      "commit"
    );
  }

  submitCritique(): void {
    const candidateSenders =
      this.sceneData.presentAgents.filter((name) => name !== this.sceneData.farmer) ||
      [];
    if (candidateSenders.length === 0) {
      this.plotActionStatus.setText("No visiting agent is currently in this house tile to critique it.");
      return;
    }
    const sender = window.prompt(
      "Critique sender (farmer name)",
      candidateSenders[0] ?? this.sceneData.farmer
    );
    if (!sender) return;
    if (!candidateSenders.includes(sender)) {
      this.plotActionStatus.setText("Critique sender must currently be inside this house.");
      return;
    }
    const text = window.prompt(
      "Critique text",
      "The rug and lamp would read better near the north wall."
    );
    if (!text) return;
    this.plotActionStatus.setText("Submitting critique...");
    this.commitAgentAction(
      sender,
      {
        action: "CritiqueHome",
        to: this.sceneData.farmer,
        text,
      },
      "plot"
    );
  }

  submitPlant(plotId: string): void {
    if (this.sceneData.location !== this.houseLocation) {
      this.plotActionStatus.setText("Planting requires the farmer to be in their own house tile.");
      return;
    }
    const seedChoices = Object.entries(this.sceneData.inventory)
      .filter(([item, quantity]) => quantity > 0 && item.endsWith("_seed"))
      .map(([item]) => item);
    if (seedChoices.length === 0) {
      this.plotActionStatus.setText("No seed inventory available.");
      return;
    }
    const defaultSeed = seedChoices[0];
    const selectedSeed = window.prompt(
      `Seed for ${plotId}`,
      defaultSeed
    );
    if (!selectedSeed) return;
    this.plotActionStatus.setText(`Planting ${selectedSeed}...`);
    this.commitAgentAction(
      this.sceneData.farmer,
      {
        action: "Plant",
        plot: plotId,
        seed: selectedSeed,
      },
      "plot"
    );
  }

  commitAgentAction(
    sender: string,
    action: Record<string, unknown>,
    statusTarget: "commit" | "plot" = "plot"
  ): void {
    const statusField =
      statusTarget === "commit" ? this.commitStatus : this.plotActionStatus;
    const actionName = String(action.action ?? "");
    if (
      ["DecorateHome", "ToilSoil", "Plant", "Water", "Harvest"].includes(actionName) &&
      this.sceneData.location !== this.houseLocation
    ) {
      statusField.setText("The acting farmer must currently be inside their own home tile.");
      return;
    }
    if (actionName === "CritiqueHome" && !this.sceneData.presentAgents.includes(sender)) {
      statusField.setText("The critic must currently be inside this house tile.");
      return;
    }
    fetch("http://127.0.0.1:10002/agent_action", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      credentials: "same-origin",
      body: JSON.stringify({
        sender,
        action,
      }),
    })
      .then((response) => response.json())
      .then((result) => {
        if (!result.ok) {
          statusField.setText(`Action failed: ${result.error}`);
          return;
        }
        const worldState = result.world_state;
        const house = worldState.houses?.[this.sceneData.farmer];
        if (!house) {
          statusField.setText("Action succeeded, but refreshed house state was missing.");
          return;
        }
        const refreshedData: HouseSceneData = {
          farmer: this.sceneData.farmer,
          house,
          plots: Object.values(worldState.farm_plots ?? {}).filter(
            (plot: any) => plot.owner === this.sceneData.farmer
          ) as Array<{ id: string; status: string; crop: string }>,
          balance: worldState.balances?.[this.sceneData.farmer] ?? 0,
          inventory: worldState.inventories?.[this.sceneData.farmer] ?? {},
          location:
            worldState.locations?.[this.sceneData.farmer] ?? house.location,
          presentAgents: Object.entries(worldState.locations ?? {})
            .filter(([, location]) => location === house.location)
            .map(([agent]) => agent),
        };
        statusField.setText(`Committed ${String(action.action)} as ${sender}.`);
        this.scene.restart(refreshedData);
      })
      .catch(() => {
        statusField.setText("Action failed: backend unavailable.");
      });
  }

  refreshDecorationText(): void {
    const decorationText =
      this.previewDecorations.length === 0
        ? "none"
        : this.previewDecorations
            .map((entry) => `${entry.item} @ (${entry.x},${entry.y})`)
            .join("\n");
    this.decorationText.setText(decorationText);
  }

  refreshInventoryText(): void {
    const inventoryText =
      Object.keys(this.sceneData.inventory).length === 0
        ? "empty"
        : Object.entries(this.sceneData.inventory)
            .map(([item, quantity]) => `${item} x${quantity}`)
            .join(", ");
    this.inventoryText.setText(inventoryText);
  }

  renderPreviewCommand(): void {
    if (this.commandHint) {
      this.commandHint.destroy();
    }
    const commandText = this.previewPlacement
      ? `Preview command: {"action":"DecorateHome","item":"${this.previewPlacement.item}","x":${this.previewPlacement.x},"y":${this.previewPlacement.y}}`
      : 'Preview command: select a decoration item, then click an empty tile.';
    this.commandHint = this.add.text(360, 300, commandText, {
      fontSize: "14px",
      color: "#f3e4c9",
      wordWrap: { width: 360 },
    });
  }

  closeHouse(): void {
    this.scene.stop();
    this.scene.resume("town-scene");
  }
}
