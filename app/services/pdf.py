from io import BytesIO

from app.core.config import Settings, get_settings
from app.core.errors import BadRequestError, OCRUnavailableError
from app.schemas.contracts import ExtractedPage


class PDFTextExtractor:
    def __init__(self, settings: Settings | None = None):
        self.settings = settings or get_settings()

    def extract_pages(self, content: bytes) -> list[ExtractedPage]:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise RuntimeError("pypdf is required for PDF ingestion") from exc

        try:
            reader = PdfReader(BytesIO(content))
        except Exception as exc:
            raise BadRequestError("Unable to read the uploaded PDF.") from exc

        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception as exc:
                raise BadRequestError(
                    "Encrypted PDFs are not supported unless they have no password."
                ) from exc

        if len(reader.pages) > self.settings.max_pdf_pages:
            raise BadRequestError(
                f"PDF contains more than the allowed {self.settings.max_pdf_pages} pages."
            )

        pages: list[ExtractedPage] = []
        for index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            pages.append(ExtractedPage(page_number=index, text=text))

        sparse_pages = []
        for page_number, (page, page_text) in enumerate(
            zip(reader.pages, pages, strict=True), start=1
        ):
            try:
                contains_image = bool(page.images)
            except Exception:
                contains_image = False
            if contains_image and len(page_text.text.strip()) < self.settings.ocr_min_text_chars:
                sparse_pages.append(page_number)
        if self.settings.ocr_enabled and sparse_pages:
            recognized = self._run_ocr(content, sparse_pages)
            for page in pages:
                if page.page_number in recognized and recognized[page.page_number].strip():
                    page.text = recognized[page.page_number]

        if not any(page.text.strip() for page in pages):
            raise BadRequestError(
                "No text could be extracted from the PDF. If it is scanned, enable OCR and "
                "install the Tesseract OCR engine."
            )

        return pages

    def _run_ocr(self, content: bytes, page_numbers: list[int]) -> dict[int, str]:
        try:
            import fitz
            import pytesseract
            from PIL import Image
        except ImportError as exc:
            raise OCRUnavailableError(
                "OCR dependencies are missing. Install PyMuPDF, Pillow, pytesseract, and Tesseract."
            ) from exc

        try:
            results = {}
            with fitz.open(stream=content, filetype="pdf") as document:
                for page_number in page_numbers:
                    page = document.load_page(page_number - 1)
                    pixmap = page.get_pixmap(dpi=self.settings.ocr_dpi, alpha=False)
                    image = Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)
                    results[page_number] = pytesseract.image_to_string(image, config="--psm 3")
            return results
        except pytesseract.pytesseract.TesseractNotFoundError as exc:
            raise OCRUnavailableError(
                "The Tesseract OCR executable was not found. Install Tesseract and make sure "
                "it is available on PATH."
            ) from exc
        except OCRUnavailableError:
            raise
        except Exception as exc:
            raise BadRequestError("OCR could not process one or more scanned PDF pages.") from exc
