
import json

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from aura.knowledge.database import KnowledgeDatabase

ROOT = Path("data/knowledge/assets")


def load_manifest_records():

    manifest_path = ROOT / "manifest.json"

    if not manifest_path.is_file():

        manifest_path = ROOT / "manifest.partial.json"

    if not manifest_path.is_file():

        return []

    manifest = json.loads(
        manifest_path.read_text(
            encoding="utf-8"
        )
    )

    return [
        record
        for record in manifest["assets"].values()
        if (
            record["entity_type"] == "hero"
            and record["asset_type"] == "portrait"
        )
    ]


def load_cached_records():

    records = []

    with KnowledgeDatabase(
        ROOT.parent / "deadlock.sqlite3"
    ) as database:

        heroes = database.connection.execute(
            "SELECT id, raw_json FROM heroes ORDER BY id"
        ).fetchall()

    for row in heroes:

        hero = json.loads(row["raw_json"])

        for path in sorted(
            (
                ROOT
                / "heroes"
                / str(row["id"])
            ).glob("portrait_*")
        ):

            records.append({
                "entity_type": "hero",
                "entity_id": row["id"],
                "entity_name": (
                    hero.get("name")
                    or hero["class_name"]
                ),
                "asset_type": "portrait",
                "local_path": path.relative_to(
                    ROOT
                ).as_posix(),
            })

    return records


records = load_manifest_records()

if not records:

    records = load_cached_records()

records.sort(
    key=lambda record: record["entity_name"].casefold()
)

if not records:

    raise RuntimeError(
        "No hero portraits available in the manifest or local cache."
    )

columns = 8
cell_width = 160
cell_height = 170

rows = (
    len(records) + columns - 1
) // columns

sheet = Image.new(
    "RGB",
    (
        columns * cell_width,
        rows * cell_height,
    ),
    (25, 27, 32),
)

draw = ImageDraw.Draw(sheet)

font = ImageFont.load_default()

for index, record in enumerate(records):

    column = index % columns
    row = index // columns

    x = column * cell_width
    y = row * cell_height

    with Image.open(
        ROOT / record["local_path"]
    ) as source:

        image = source.convert("RGBA")

        image.thumbnail(
            (140, 130),
            Image.Resampling.LANCZOS,
        )

        image_x = (
            x + (cell_width - image.width) // 2
        )

        image_y = (
            y + (130 - image.height) // 2
        )

        sheet.paste(
            image,
            (image_x, image_y),
            image,
        )

    label = record["entity_name"]

    draw.text(
        (x + cell_width // 2, y + 145),
        label,
        font=font,
        fill="white",
        anchor="mm",
    )

    draw.text(
        (x + cell_width // 2, y + 159),
        f"ID: {record['entity_id']}",
        font=font,
        fill=(160, 160, 160),
        anchor="mm",
    )

output = Path(
    "data/debug/visual_assets/hero_contact_sheet.png"
)

output.parent.mkdir(
    parents=True,
    exist_ok=True,
)

sheet.save(output)

print("Heroes:", len(records))
print("Contact sheet:", output)
