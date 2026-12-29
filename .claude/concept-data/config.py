"""Shared settings for the concept-wiki scripts.

The wiki root is the folder that holds your course folders and the Concepts/
folder. Run the scripts from that folder, or set WIKI_ROOT to point at it.
Course folders are listed in courses.json (copy courses.example.json).
"""
import json, os

VAULT = os.path.abspath(os.environ.get("WIKI_ROOT", os.getcwd()))
DATA_DIR = os.path.join(VAULT, ".claude", "concept-data")
CURATED = os.path.join(DATA_DIR, "concepts-curated.json")
CONCEPTS_DIR = os.path.join(VAULT, "Concepts")


def course_prefixes():
    """Map course name -> folder prefix, e.g. {"Perception": "Perception/"}."""
    path = os.path.join(DATA_DIR, "courses.json")
    if not os.path.exists(path):
        path = os.path.join(DATA_DIR, "courses.example.json")
    with open(path, encoding="utf-8") as f:
        courses = json.load(f)
    return {name: (p if p.endswith("/") else p + "/") for name, p in courses.items()}
