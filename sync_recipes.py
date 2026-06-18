#!/usr/bin/env python3
"""
sync_recipes.py — syncs recipes.json into the RECIPES_DATA in index.html
Run after add_recipe.py to keep index.html up to date.
"""

import json
import re
from pathlib import Path

RECIPES_JSON = Path(__file__).parent / "recipes.json"
INDEX_HTML = Path(__file__).parent / "index.html"

with open(RECIPES_JSON) as f:
    data = json.load(f)

recipes = data["recipes"]

# Strip ingredients-only fields for the embedded data (keep instructions out to save space)
embedded = []
for r in recipes:
    embedded.append({
        "id": r["id"],
        "name": r["name"],
        "category": r["category"],
        "ingredients": r.get("ingredients", [])
    })

new_data = json.dumps(embedded, separators=(',', ':'))

html = INDEX_HTML.read_text()
match = re.search(r'const RECIPES_DATA = \[.*?\];', html, re.DOTALL)
if match:
    updated = html[:match.start()] + f'const RECIPES_DATA = {new_data};' + html[match.end():]
else:
    updated = html

if updated == html:
    print("⚠️  No change detected — RECIPES_DATA pattern not found.")
else:
    INDEX_HTML.write_text(updated)
    print(f"✅ index.html updated with {len(recipes)} recipes.")
