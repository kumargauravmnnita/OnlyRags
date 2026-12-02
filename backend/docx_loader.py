
from pathlib import Path
from docx import Document
from docx.text.paragraph import Paragraph
from docx.table import Table
from docx.oxml.text.paragraph import CT_P
from docx.oxml.table import CT_Tbl


def load_docx(file_path: str | Path) -> list[dict]:
    """
    Extract paragraphs and table rows from a DOCX document.

    Preserve the original document name and internal location
    of each extracted piece of text.
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(f"DOCX not found: {path}")

    if path.suffix.lower() != ".docx":
        raise ValueError("The provided file is not a DOCX.")

    doc = Document(path)

    records = []

    paragraph_number = 0
    table_number = 0

    # Read document elements in their original order
    for element in doc.element.body.iterchildren():

        # Handle paragraphs
        if isinstance(element, CT_P):

            paragraph_number += 1

            paragraph = Paragraph(element, doc)
            text = paragraph.text.strip()

            if not text:
                continue

            records.append({
                "text": text,
                "metadata": {
                    "source_type": "document",
                    "format": "docx",
                    "filename": path.name,
                    "element_type": "paragraph",
                    "paragraph_index": paragraph_number,
                    "locator": f"paragraph-{paragraph_number}"
                }
            })

        # Handle tables
        elif isinstance(element, CT_Tbl):

            table_number += 1

            table = Table(element, doc)

            for row_number, row in enumerate(
                table.rows, start=1
            ):

                cells = [
                    cell.text.strip().replace("\n", " ")
                    for cell in row.cells
                ]

                row_text = " | ".join(
                    cell for cell in cells if cell
                )

                if not row_text:
                    continue

                records.append({
                    "text": row_text,
                    "metadata": {
                        "source_type": "document",
                        "format": "docx",
                        "filename": path.name,
                        "element_type": "table_row",
                        "table_index": table_number,
                        "row_index": row_number,
                        "locator": (
                            f"table-{table_number}-row-{row_number}"
                        )
                    }
                })

    if not records:
        raise ValueError(
            f"No extractable text found in {path.name}"
        )

    return records
