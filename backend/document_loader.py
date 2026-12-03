from pathlib import Path

from pypdf import PdfReader


def load_pdf(file_path: str | Path) -> list[dict]:
    """
    Extract text from every page of a PDF.

    Each page becomes one searchable record.

    Citation format:
        [DOC: filename.pdf#p1]
        [DOC: filename.pdf#p2]
    """

    path = Path(file_path)

    if not path.is_file():
        raise FileNotFoundError(
            f"PDF file not found: {path}"
        )

    try:
        reader = PdfReader(str(path))

        # Handle encrypted PDFs when an empty password works.
        if reader.is_encrypted:
            try:
                result = reader.decrypt("")

                if not result:
                    raise ValueError(
                        f"PDF is password protected: {path.name}"
                    )

            except Exception as error:
                raise ValueError(
                    f"Could not decrypt PDF {path.name}: {error}"
                ) from error

    except Exception as error:
        raise ValueError(
            f"Could not open PDF {path.name}: {error}"
        ) from error

    records = []

    for page_index, page in enumerate(reader.pages):

        # Page numbers in citations start from 1.
        page_number = page_index + 1

        try:
            text = page.extract_text() or ""

        except Exception as error:
            print(
                f"WARNING: Could not extract page "
                f"{page_number} from {path.name}: {error}"
            )
            continue

        text = text.strip()

        # Skip empty pages, but preserve their original
        # page numbering for citations.
        if not text:
            print(
                f"WARNING: Page {page_number} has no "
                f"extractable text in {path.name}"
            )
            continue

        citation = (
            f"[DOC: {path.name}#p{page_number}]"
        )

        records.append({
            "text": text,
            "metadata": {
                "source_type": "document",
                "format": "pdf",
                "filename": path.name,
                "page": page_number,
                "citation": citation
            }
        })

    print(
        f"Extracted {len(records)} text pages "
        f"from {path.name} "
        f"(total PDF pages: {len(reader.pages)})"
    )

    return records
