import json
from pathlib import Path

WORKFLOW_DIR = (
    Path(__file__).resolve().parent.parent
    / "n8n"
    / "workflows"
)


def clean_workflow(path: Path) -> None:

    workflow = json.loads(
        path.read_text(encoding="utf-8-sig")
    )

    # Remove instance-specific metadata
    for key in [
        "id",
        "versionId",
        "meta",
        "tags",
        "pinData",
        "staticData",
        "createdAt",
        "updatedAt",
        "activeVersionId",
    ]:
        workflow.pop(key, None)

    # Keep imported workflows inactive
    workflow["active"] = False

    # Remove local credential references
    for node in workflow["nodes"]:
        node.pop("credentials", None)
        node.pop("webhookId", None)

    path.write_text(
        json.dumps(
            workflow,
            indent=2,
            ensure_ascii=False,
        ) + "\n",
        encoding="utf-8",
    )

    print(f"Cleaned: {path.name}")


def main() -> None:

    for path in sorted(WORKFLOW_DIR.glob("*.json")):
        clean_workflow(path)


if __name__ == "__main__":
    main()