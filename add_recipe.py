#!/usr/bin/env python3
"""
add_recipe.py — paste a YouTube URL, get ingredients extracted and added to recipes.json
Usage: python3 add_recipe.py <youtube_url>
"""

import sys
import json
import re
import subprocess
import urllib.request
from pathlib import Path

RECIPES_JSON = Path(__file__).parent / "recipes.json"
CATEGORIES = ["healthy", "indian", "everything_else"]

def get_anthropic_client():
    try:
        import anthropic
        import os
        api_key = os.environ.get("ANTHROPIC_API_KEY")
        if not api_key:
            print("❌ ANTHROPIC_API_KEY environment variable not set.")
            print("   Run: export ANTHROPIC_API_KEY=sk-ant-...")
            sys.exit(1)
        return anthropic.Anthropic(api_key=api_key)
    except ImportError:
        print("❌ anthropic not installed. Run: pip3 install anthropic")
        sys.exit(1)

def get_youtube_description(url):
    print(f"📺 Fetching YouTube description...")
    import certifi
    import os
    env = os.environ.copy()
    env["SSL_CERT_FILE"] = certifi.where()
    env["REQUESTS_CA_BUNDLE"] = certifi.where()
    result = subprocess.run(
        ["yt-dlp", "--no-check-certificate", "--skip-download", "--print", "description", "--print", "title", url],
        capture_output=True, text=True, env=env
    )
    if result.returncode != 0:
        print(f"❌ yt-dlp failed: {result.stderr}")
        sys.exit(1)
    lines = result.stdout.strip().split("\n")
    # yt-dlp prints title first, then description
    title = lines[0] if lines else "Unknown"
    description = "\n".join(lines[1:]) if len(lines) > 1 else ""
    return title, description

def extract_urls_from_text(text):
    return re.findall(r'https?://[^\s\)\]\"\']+', text)

def fetch_url(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw = resp.read().decode("utf-8", errors="ignore")
        # Strip HTML tags roughly
        clean = re.sub(r'<[^>]+>', ' ', raw)
        clean = re.sub(r'\s+', ' ', clean)
        return clean[:8000]  # cap at 8k chars
    except Exception as e:
        print(f"   ⚠️  Could not fetch {url}: {e}")
        return None

def extract_ingredients_with_claude(client, text, title):
    print("🤖 Asking Claude to extract ingredients...")
    prompt = f"""You are extracting ingredients from a recipe.

Recipe title: {title}

Text to extract from:
{text[:6000]}

Extract ONLY the ingredients list. Return a JSON array like this:
[
  {{"item": "chicken breast", "quantity": 2, "unit": "whole"}},
  {{"item": "garlic cloves", "quantity": 3, "unit": "whole"}},
  {{"item": "olive oil", "quantity": 2, "unit": "tbsp"}}
]

Rules:
- quantity should be a number or null if unspecified
- unit should be the measurement unit, or "to taste" / "as needed" if unspecified
- Do not include instructions, only ingredients
- Return only the JSON array, no other text"""

    message = client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=1024,
        messages=[{"role": "user", "content": prompt}]
    )
    raw = message.content[0].text.strip()
    # Extract JSON array from response
    match = re.search(r'\[.*\]', raw, re.DOTALL)
    if not match:
        print("❌ Could not parse ingredients from Claude response.")
        print(raw)
        sys.exit(1)
    return json.loads(match.group())

def has_ingredients(text):
    keywords = ["ingredient", "you'll need", "you will need", "serves", "tbsp", "tsp", "cup", "pound", "oz", "gram"]
    return any(k.lower() in text.lower() for k in keywords)

def slugify(name):
    return re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 add_recipe.py <youtube_url>")
        sys.exit(1)

    url = sys.argv[1]
    client = get_anthropic_client()

    # Step 1: get title + description
    title, description = get_youtube_description(url)
    print(f"🎬 Title: {title}")

    # Step 2: decide what text to use
    source_text = description
    if not has_ingredients(description):
        print("📄 No ingredients in description — checking for linked pages...")
        urls_in_desc = extract_urls_from_text(description)
        found = False
        for linked_url in urls_in_desc:
            # skip YouTube/social links
            if any(x in linked_url for x in ["youtube.com", "youtu.be", "instagram.com", "twitter.com", "facebook.com"]):
                continue
            print(f"   🔗 Trying: {linked_url}")
            page_text = fetch_url(linked_url)
            if page_text and has_ingredients(page_text):
                print(f"   ✅ Found ingredients at {linked_url}")
                source_text = page_text
                found = True
                break
        if not found:
            print("⚠️  No ingredients found in description or linked pages.")
            print("   You can paste the ingredient text manually below (Ctrl+D when done):")
            source_text = sys.stdin.read()

    # Step 3: extract ingredients via Claude
    ingredients = extract_ingredients_with_claude(client, source_text, title)
    print(f"\n✅ Found {len(ingredients)} ingredients:")
    for ing in ingredients:
        qty = f"{ing['quantity']} " if ing.get('quantity') else ""
        print(f"   • {ing['item']} — {qty}{ing.get('unit', '')}")

    # Step 4: confirm recipe name + category
    print(f"\n📝 Recipe name [{title}]: ", end="")
    name_input = input().strip()
    name = name_input if name_input else title

    print(f"\n📂 Category:")
    for i, cat in enumerate(CATEGORIES, 1):
        print(f"   {i}. {cat}")
    print("Choose [1/2/3]: ", end="")
    cat_choice = input().strip()
    try:
        category = CATEGORIES[int(cat_choice) - 1]
    except (ValueError, IndexError):
        category = "everything_else"

    # Step 5: append to recipes.json
    with open(RECIPES_JSON) as f:
        data = json.load(f)

    new_recipe = {
        "id": slugify(name),
        "name": name,
        "category": category,
        "ingredients": ingredients,
        "source": url
    }
    data["recipes"].append(new_recipe)

    with open(RECIPES_JSON, "w") as f:
        json.dump(data, f, indent=2)

    print(f"\n🎉 Added \"{name}\" to recipes.json!")
    print(f"   Don't forget to also update index.html RECIPES_DATA and push to GitHub.")

if __name__ == "__main__":
    main()
