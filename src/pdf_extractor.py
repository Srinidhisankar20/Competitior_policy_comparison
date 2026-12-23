
import pymupdf
import json
import logging
from pathlib import Path


# --------------------------------------------------
# 1. Project directory configuration
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data/sample input pdfs"
OUTPUT_DIR = BASE_DIR / "extracted_data"

# Create output directory if it does not exist
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# 2. Logging configuration
# --------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# 3. Extract text from a single PDF
# --------------------------------------------------

def extract_text_from_pdf(pdf_path: Path) -> dict:
    """
    Extract text from a PDF using PyMuPDF.

    Returns:
        Dictionary containing:
        - Document name
        - PDF path
        - Total number of pages
        - Extracted text for each page
    """

    pages_data = []

    try:
        with pymupdf.open(pdf_path) as doc:

            total_pages = len(doc)

            logger.info(
                f"Processing {pdf_path.name} | "
                f"Total pages: {total_pages}"
            )

            for page_number, page in enumerate(doc, start=1):

                # Extract text from the current page
                page_text = page.get_text("text").strip()

                # Store page-level extraction
                page_data = {
                    "page_number": page_number,
                    "text": page_text,
                    "has_text": bool(page_text)
                }

                pages_data.append(page_data)

                if not page_text:
                    logger.warning(
                        f"No text found on page {page_number} "
                        f"of {pdf_path.name}"
                    )

        extracted_data = {
            "document_name": pdf_path.name,
            "document_path": str(pdf_path),
            "total_pages": total_pages,
            "pages": pages_data
        }

        return extracted_data

    except Exception as e:

        logger.exception(
            f"Failed to process PDF: {pdf_path.name}"
        )

        raise RuntimeError(
            f"PDF extraction failed for {pdf_path.name}: {e}"
        ) from e


# --------------------------------------------------
# 4. Save extracted text as JSON
# --------------------------------------------------

def save_extracted_data(extracted_data: dict) -> Path:
    """
    Save extracted PDF text into a JSON file.
    """

    document_name = Path(
        extracted_data["document_name"]
    ).stem

    output_file = OUTPUT_DIR / f"{document_name}.json"

    with open(output_file, "w", encoding="utf-8") as file:

        json.dump(
            extracted_data,
            file,
            indent=4,
            ensure_ascii=False
        )

    logger.info(f"Saved extracted data: {output_file}")

    return output_file


# --------------------------------------------------
# 5. Process all PDFs in the data directory
# --------------------------------------------------

def process_all_pdfs():

    if not DATA_DIR.exists():

        logger.error(
            f"Data directory does not exist: {DATA_DIR}"
        )

        return

    pdf_files = list(DATA_DIR.glob("*.pdf"))

    if not pdf_files:

        logger.warning(
            f"No PDF files found in: {DATA_DIR}"
        )

        return

    successful_files = 0
    failed_files = 0

    logger.info(
        f"Found {len(pdf_files)} PDF files."
    )

    for pdf_path in pdf_files:

        try:

            extracted_data = extract_text_from_pdf(pdf_path)

            output_file = save_extracted_data(
                extracted_data
            )

            successful_files += 1

            print("\n" + "=" * 60)
            print(f"Document: {pdf_path.name}")
            print(f"Pages: {extracted_data['total_pages']}")
            print(f"JSON saved: {output_file.name}")

            for page in extracted_data["pages"]:

                print(
                    f"\n--- Page {page['page_number']} ---"
                )

                print(
                    page["text"][:500]
                    if page["text"]
                    else "[No text found]"
                )

            print("=" * 60)

        except Exception as e:

            failed_files += 1

            logger.error(
                f"Could not process {pdf_path.name}: {e}"
            )

    # Final summary
    print("\n\n========== EXTRACTION SUMMARY ==========")

    print(f"Total PDFs found : {len(pdf_files)}")
    print(f"Successful       : {successful_files}")
    print(f"Failed           : {failed_files}")

    print(f"\nExtracted JSON files are stored in:")
    print(OUTPUT_DIR)


# --------------------------------------------------
# 6. Main execution
# --------------------------------------------------

if __name__ == "__main__":

    process_all_pdfs()

