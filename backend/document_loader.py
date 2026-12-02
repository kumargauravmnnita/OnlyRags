from pathlib import Path
import pymupdf

def load_pdf(file_path: str | Path) -> list[dict]:
    """
    Read a PDF and extract text from every page.
    Each page is returned separately with its citation metadata.
    """

    path = Path(file_path)

    # Check whether the file exists
    if not path.is_file():
        raise FileNotFoundError(f"PDF not found: {path}")

    # Make sure the provided file is a PDF
    if path.suffix.lower() != ".pdf":
        raise ValueError("The provided file is not a PDF.")

    pages = []

    # Open the PDF safely
    with pymupdf.open(path) as pdf:

        # Read each page separately
        for page_number, page in enumerate(pdf, start=1):

            # Extract text from the current page
            text = page.get_text("text").strip()

            # Skip pages without extractable text
            if not text:
                continue

            # Save extracted text and its original source
            pages.append({
                "text": text,

                "metadata": {
                    "source_type": "document",
                    "format": "pdf",
                    "filename": path.name,
                    "page": page_number,
                    "citation": (
                        f"[DOC: {path.name}#p{page_number}]"
                    )
                }
            })

    if not pages:
        raise ValueError(
            f"No extractable text found in PDF: {path.name}"
        )

    return pages
