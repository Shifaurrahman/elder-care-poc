import base64
import io
import os
from pypdf import PdfReader
from docx import Document as DocxDocument
from anthropic import Anthropic

# If pypdf finds fewer characters than this, treat the PDF as scanned
MIN_TEXT_CHARS = 50

EXTRACTION_PROMPT = (
    "Extract all the text from this document exactly as written, "
    "keeping the original order. Return only the extracted text, "
    "with no commentary."
)


def _get_model() -> str:
    # Read at call time, so the value from .env is always used
    return os.getenv("CLAUDE_MODEL", "claude-haiku-5-5")


def _pdf_text_with_pypdf(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return "\n".join((page.extract_text() or "") for page in reader.pages).strip()


def _pdf_text_with_claude(data: bytes) -> str:
    client = Anthropic()  # reads ANTHROPIC_API_KEY from the environment
    encoded = base64.standard_b64encode(data).decode("utf-8")

    response = client.messages.create(
        model=_get_model(),
        max_tokens=8000,
        messages=[
            {
                "role": "user",
                "content": [
                    {
                        "type": "document",
                        "source": {
                            "type": "base64",
                            "media_type": "application/pdf",
                            "data": encoded,
                        },
                    },
                    {"type": "text", "text": EXTRACTION_PROMPT},
                ],
            }
        ],
    )

    return "".join(block.text for block in response.content if block.type == "text").strip()


def extract_text(file_type: str, data: bytes) -> str:
    if file_type == "pdf":
        text = _pdf_text_with_pypdf(data)
        if len(text) >= MIN_TEXT_CHARS:
            return text

        # Little or no text: probably a scan, so use Claude
        if not os.getenv("ANTHROPIC_API_KEY"):
            return text  # no key set: return what pypdf found
        return _pdf_text_with_claude(data)

    if file_type == "docx":
        doc = DocxDocument(io.BytesIO(data))
        return "\n".join(p.text for p in doc.paragraphs).strip()

    if file_type == "txt":
        return data.decode("utf-8", errors="replace").strip()

    raise ValueError("Unsupported file type")