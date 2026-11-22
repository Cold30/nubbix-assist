"""Load the three supplied files, failing explicitly if one is missing."""

from pathlib import Path

from .models import Document


CORPUS_FILES = {
    "hr_policies.md": "HR",
    "it_manual.md": "IT",
    "finance_processes.md": "Finance",
}


def load_corpus(directory: Path) -> list[Document]:
    documents = []
    for filename, domain in CORPUS_FILES.items():
        text = (directory / filename).read_text(encoding="utf-8")
        if not text.strip():
            raise ValueError(f"Empty corpus document: {filename}")
        documents.append(Document(f"data/corpus/{filename}", domain, text))
    return documents
