import hashlib
import json
import subprocess
import sys
from pathlib import Path


PRESET_PATH = Path("presets")
INDEX_PATH = PRESET_PATH / "index.json"


def calculate_sha256(document):
    content = {key: value for key, value in document.items() if key != "sha256"}
    serialized_content = json.dumps(
        content,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    )
    return hashlib.sha256(serialized_content.encode("utf-8")).hexdigest()


def get_preset_paths():
    return sorted(
        path
        for path in PRESET_PATH.glob("*.json")
        if path.name != INDEX_PATH.name
    )


def get_previous_document(base_revision, preset_path):
    if not base_revision.strip("0"):
        return None

    result = subprocess.run(
        ["git", "show", f"{base_revision}:{preset_path.as_posix()}"],
        capture_output=True,
    )
    if result.returncode != 0:
        return None

    return json.loads(result.stdout)


def validate_preset(preset_path, base_revision):
    problems = []
    document = json.loads(preset_path.read_bytes())

    if calculate_sha256(document) != document.get("sha256"):
        problems.append(f"{preset_path}: sha256 does not match the content")

    armor_sets = list(document.get("armor_sets", {}).values())
    unique_armor_sets = {
        json.dumps(armor, sort_keys=True)
        for armor in armor_sets
    }
    if len(unique_armor_sets) != len(armor_sets):
        problems.append(
            f"{preset_path}: two armor sets are identical and can be merged"
        )

    if any(not quest.get("monster") for quest in document.get("quests", [])):
        problems.append(f"{preset_path}: missing monster in quest")

    previous = get_previous_document(base_revision, preset_path)
    if previous is not None:
        changed_content = previous.get("sha256") != document.get("sha256")
        version_not_increased = (
            document.get("version", 0) <= previous.get("version", 0)
        )
        if changed_content and version_not_increased:
            problems.append(
                f"{preset_path}: changed without bumping version "
                f"({previous.get('version')} -> {document.get('version')})"
            )

    return problems


def validate_index(preset_paths):
    if INDEX_PATH.exists():
        index_document = json.loads(INDEX_PATH.read_bytes())
        listed_versions = {
            entry.get("name"): entry.get("version")
            for entry in index_document.get("files", [])
        }
    else:
        listed_versions = {}

    preset_versions = {
        path.name: json.loads(path.read_bytes()).get("version")
        for path in preset_paths
    }

    if listed_versions != preset_versions:
        return ["index.json does not list every file with its version"]
    return []


def main():
    base_revision = sys.argv[1] if len(sys.argv) > 1 else ""
    preset_paths = get_preset_paths()

    problems = []
    for preset_path in preset_paths:
        problems.extend(validate_preset(preset_path, base_revision))
    problems.extend(validate_index(preset_paths))

    print("\n".join(problems) or "all files OK")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
