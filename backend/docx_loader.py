from pathlib import Path
import zipfile
import xml.etree.ElementTree as ET

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
TAG_BODY = f"{{{W_NS}}}body"
TAG_P = f"{{{W_NS}}}p"
TAG_TBL = f"{{{W_NS}}}tbl"
TAG_TR = f"{{{W_NS}}}tr"
TAG_TC = f"{{{W_NS}}}tc"
TAG_T = f"{{{W_NS}}}t"
TAG_TAB = f"{{{W_NS}}}tab"
TAG_BR = f"{{{W_NS}}}br"


def _extract_paragraph_text(p_element: ET.Element) -> str:
    """Extract plain text from a <w:p> element, preserving tabs and line breaks."""
    parts: list[str] = []
    for node in p_element.iter():
        if node.tag == TAG_T and node.text:
            parts.append(node.text)
        elif node.tag == TAG_TAB:
            parts.append("\t")
        elif node.tag == TAG_BR:
            parts.append("\n")
    return "".join(parts).strip()


def _extract_cell_text(tc_element: ET.Element) -> str:
    """Extract plain text from a <w:tc> table cell element."""
    paragraphs = [
        _extract_paragraph_text(p)
        for p in tc_element.findall(f".//{TAG_P}")
    ]
    joined = " ".join(p for p in paragraphs if p)
    return " ".join(joined.split())


def load_docx(file_path: str | Path) -> list[dict]:
    """
    Extract paragraphs and table rows from a DOCX document using
    Python's standard-library zipfile and xml.etree.ElementTree
    (no lxml / native DLL dependency).

    Preserve the original document name and internal location
    of each extracted piece of text.
    """
    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"DOCX not found: {path}")

    if path.suffix.lower() != ".docx":
        raise ValueError("The provided file is not a DOCX.")

    try:
        with zipfile.ZipFile(path, "r") as archive:
            if "word/document.xml" not in archive.namelist():
                raise ValueError(
                    f"Invalid DOCX (missing word/document.xml): {path.name}"
                )
            xml_bytes = archive.read("word/document.xml")
    except zipfile.BadZipFile as error:
        raise ValueError(f"Corrupted DOCX archive {path.name}: {error}") from error

    root = ET.fromstring(xml_bytes)
    body = root.find(TAG_BODY)
    if body is None:
        raise ValueError(f"DOCX has no document body: {path.name}")

    records: list[dict] = []
    paragraph_number = 0
    table_number = 0

    # Read document elements in their original order
    for element in body:
        # Handle paragraphs
        if element.tag == TAG_P:
            paragraph_number += 1
            text = _extract_paragraph_text(element)
            if not text:
                continue

            locator = f"paragraph-{paragraph_number}"
            records.append({
                "text": text,
                "metadata": {
                    "source_type": "document",
                    "format": "docx",
                    "filename": path.name,
                    "element_type": "paragraph",
                    "paragraph_index": paragraph_number,
                    "locator": locator,
                    "citation": f"[DOC: {path.name}#{locator}]",
                },
            })

        # Handle tables
        elif element.tag == TAG_TBL:
            table_number += 1

            for row_number, row in enumerate(element.findall(TAG_TR), start=1):
                cells = [
                    _extract_cell_text(cell)
                    for cell in row.findall(TAG_TC)
                ]
                row_text = " | ".join(cell for cell in cells if cell)
                if not row_text:
                    continue

                locator = f"table-{table_number}-row-{row_number}"
                records.append({
                    "text": row_text,
                    "metadata": {
                        "source_type": "document",
                        "format": "docx",
                        "filename": path.name,
                        "element_type": "table_row",
                        "table_index": table_number,
                        "row_index": row_number,
                        "locator": locator,
                        "citation": f"[DOC: {path.name}#{locator}]",
                    },
                })

    if not records:
        raise ValueError(f"No extractable text found in {path.name}")

    return records
