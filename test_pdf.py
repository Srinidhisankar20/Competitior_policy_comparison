import pymupdf
from pathlib import Path

pdf_folder = Path("data/sample input pdfs")

for pdf_file in pdf_folder.glob("*.pdf"):
    doc = pymupdf.open(pdf_file)
    text = "".join(page.get_text() for page in doc)

    print(f"\nFile: {pdf_file.name}")
    print(f"Pages: {len(doc)}")
    print(f"Extracted characters: {len(text)}")
    print(f"Selectable text: {'YES' if text.strip() else 'NO'}")

    doc.close()