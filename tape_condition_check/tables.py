"""Sale-condition tables bundled with the package."""
import json
import os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "tables.json"), encoding="utf-8") as source:
    FAMILIES = json.load(source)["families"]

ROWS = {family: {row["code"]: row for row in data["rows"]}
        for family, data in FAMILIES.items()}
