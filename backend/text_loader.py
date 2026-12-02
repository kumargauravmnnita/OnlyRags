from pathlib import Path

def load_text_file(file_path: str | Path) -> list[dict]:
    """
    Read a TXT or Markdown document.

    Preserve its original filename and citation information.
    """
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    extension = path.suffix.lower()

    if extension not in [".txt", ".md"]:
        raise ValueError("Only TXT and Markdown files are supported.")

    # Read the complete file
    text = path.read_text(
        encoding="utf-8-sig",
        errors="replace"
    ).strip()

    if not text:
        raise ValueError(f"No text found in {path.name}")

    # Preserve the original document information
    record = {
        "text": text,

        "metadata": {
            "source_type": "document",
            "format": extension.lstrip("."),
            "filename": path.name,
            "citation": f"[DOC: {path.name}]"
        }
    }

    return [record]
