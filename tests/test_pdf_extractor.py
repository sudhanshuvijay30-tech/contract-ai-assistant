import pytest

from app.core.config import Settings
from app.core.errors import BadRequestError
from app.services.pdf import PDFTextExtractor


class FakePage:
    images = [object()]

    def extract_text(self):
        return ""


class FakeReader:
    is_encrypted = False
    pages = [FakePage()]

    def __init__(self, _stream):
        pass


def test_ocr_fallback_is_used_for_image_only_page(monkeypatch):
    monkeypatch.setattr("pypdf.PdfReader", FakeReader)
    extractor = PDFTextExtractor(Settings(ocr_enabled=True))
    monkeypatch.setattr(extractor, "_run_ocr", lambda _content, _pages: {1: "OCR contract text"})

    pages = extractor.extract_pages(b"pdf bytes")

    assert pages[0].text == "OCR contract text"


def test_ocr_is_not_used_for_pages_without_images(monkeypatch):
    page = FakePage()
    page.images = []

    class ReaderWithoutImages(FakeReader):
        pages = [page]

    monkeypatch.setattr("pypdf.PdfReader", ReaderWithoutImages)
    extractor = PDFTextExtractor(Settings(ocr_enabled=True))
    monkeypatch.setattr(
        extractor,
        "_run_ocr",
        lambda *_args: pytest.fail("OCR should only be run on image-only pages"),
    )

    with pytest.raises(BadRequestError, match="No text could be extracted"):
        extractor.extract_pages(b"pdf bytes")
