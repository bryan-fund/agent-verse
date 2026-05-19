#!/usr/bin/env python3
from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path

from PIL import Image


ROOT = Path("/Users/jaden/Documents/agentverse")
ZIP_PATH = Path("/Users/jaden/Downloads/Pixel Crawler - Free Pack 2.0.4.zip")
TILESET_OUT = ROOT / "ui/dist/assets/tilemaps/tiles/tileset.png"
MAP_OUT = ROOT / "ui/dist/assets/tilemaps/json/town.json"
TILE_SIZE = 16
COLUMNS = 8


def crop_tiles(image_path: Path) -> list[Image.Image]:
    image = Image.open(image_path).convert("RGBA")
    width, height = image.size
    tiles: list[Image.Image] = []
    for top in range(0, height, TILE_SIZE):
        for left in range(0, width, TILE_SIZE):
            tile = image.crop((left, top, left + TILE_SIZE, top + TILE_SIZE))
            if tile.getbbox() is not None:
                tiles.append(tile)
    return tiles


def build_atlas(groups: dict[str, list[Image.Image]]) -> tuple[Image.Image, dict[str, list[int]]]:
    all_tiles: list[Image.Image] = []
    gid_groups: dict[str, list[int]] = {}
    gid = 1
    for group_name, tiles in groups.items():
        gid_groups[group_name] = list(range(gid, gid + len(tiles)))
        gid += len(tiles)
        all_tiles.extend(tiles)

    rows = (len(all_tiles) + COLUMNS - 1) // COLUMNS
    atlas = Image.new("RGBA", (COLUMNS * TILE_SIZE, rows * TILE_SIZE), (0, 0, 0, 0))
    for index, tile in enumerate(all_tiles):
        x = (index % COLUMNS) * TILE_SIZE
        y = (index // COLUMNS) * TILE_SIZE
        atlas.paste(tile, (x, y))
    return atlas, gid_groups


def remap_layer(layer: dict, gid_pool: list[int]) -> None:
    unique_values = sorted({value for value in layer["data"] if value})
    mapping = {value: gid_pool[index % len(gid_pool)] for index, value in enumerate(unique_values)}
    layer["data"] = [mapping.get(value, 0) for value in layer["data"]]


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmpdir = Path(tmp)
        with zipfile.ZipFile(ZIP_PATH) as archive:
            archive.extractall(tmpdir)

        pack_root = tmpdir / "Pixel Crawler - Free Pack"
        groups = {
            "ground": crop_tiles(pack_root / "Environment/Tilesets/Floors_Tiles.png")
            + crop_tiles(pack_root / "Environment/Structures/Buildings/Floors.png"),
            "wall": crop_tiles(pack_root / "Environment/Tilesets/Wall_Tiles.png")
            + crop_tiles(pack_root / "Environment/Tilesets/Wall_Variations.png"),
            "tree": crop_tiles(pack_root / "Environment/Props/Static/Vegetation.png"),
            "house": crop_tiles(pack_root / "Environment/Structures/Buildings/Walls.png")
            + crop_tiles(pack_root / "Environment/Structures/Buildings/Roofs.png")
            + crop_tiles(pack_root / "Environment/Structures/Buildings/Props.png"),
            "flower": crop_tiles(pack_root / "Environment/Props/Static/Vegetation.png"),
        }

        atlas, gid_groups = build_atlas(groups)
        TILESET_OUT.parent.mkdir(parents=True, exist_ok=True)
        atlas.save(TILESET_OUT)

        town = json.loads(MAP_OUT.read_text())
        tileset = town["tilesets"][0]
        tileset["image"] = "../tiles/tileset.png"
        tileset["columns"] = COLUMNS
        tileset["imagewidth"] = atlas.width
        tileset["imageheight"] = atlas.height
        tileset["tilecount"] = (atlas.width // TILE_SIZE) * (atlas.height // TILE_SIZE)
        tileset["tilewidth"] = TILE_SIZE
        tileset["tileheight"] = TILE_SIZE
        tileset.pop("tiles", None)

        layer_to_group = {
            "ground": "ground",
            "wall": "wall",
            "tree": "tree",
            "house": "house",
            "flower": "flower",
        }
        for layer in town["layers"]:
            if layer.get("type") == "tilelayer" and layer["name"] in layer_to_group:
                remap_layer(layer, gid_groups[layer_to_group[layer["name"]]])

        MAP_OUT.write_text(json.dumps(town, separators=(",", ":")))


if __name__ == "__main__":
    main()
