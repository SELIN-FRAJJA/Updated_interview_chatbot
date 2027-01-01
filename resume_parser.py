import os
import re
from datetime import datetime
from typing import Dict, Any, Tuple
import pymupdf as fitz  # PyMuPDF
import docx  # python-docx
from config import settings


class ResumeParser:
    """
    Resume Parsing Pipeline using PyMuPDF (for PDF) and python-docx (for DOC/DOCX).
    Extracts text, structures key sections, and exports to plain text in the root directory.
    """

    @staticmethod
    def parse_pdf(file_input: Any) -> str:
        """
        Parses PDF file using PyMuPDF (fitz).
        file_input can be a file path (str) or file bytes (bytes).
        """
        text_content = []
        try:
            if isinstance(file_input, bytes):
                doc = fitz.open(stream=file_input, filetype="pdf")
            else:
                doc = fitz.open(file_input)

            for page_num in range(len(doc)):
                page = doc[page_num]
                page_text = page.get_text("text")
                if page_text.strip():
                    text_content.append(
                        f"--- PAGE {page_num + 1} ---\n" + page_text.strip()
                    )

            doc.close()
        except Exception as e:
            raise ValueError(f"PyMuPDF failed to parse PDF: {str(e)}")

        return "\n\n".join(text_content)

    @staticmethod
    def parse_docx(file_input: Any) -> str:
        """
        Parses DOC/DOCX file using python-docx.
        file_input can be a file path (str) or file bytes (bytes).
        """
        text_content = []
        try:
            import io

            if isinstance(file_input, bytes):
                doc_stream = io.BytesIO(file_input)
                doc = docx.Document(doc_stream)
            else:
                doc = docx.Document(file_input)

            # Process Paragraphs
            for p in doc.paragraphs:
                if p.text.strip():
                    if p.style and p.style.name.startswith("Heading"):
                        text_content.append(f"\n[SECTION: {p.text.strip().upper()}]")
                    else:
                        text_content.append(p.text.strip())

            # Process Tables
            for table_idx, table in enumerate(doc.tables):
                table_lines = []
                for row in table.rows:
                    row_data = [
                        cell.text.strip() for cell in row.cells if cell.text.strip()
                    ]
                    if row_data:
                        table_lines.append(" | ".join(row_data))
                if table_lines:
                    text_content.append(
                        f"\n--- TABLE {table_idx + 1} ---\n" + "\n".join(table_lines)
                    )

        except Exception as e:
            raise ValueError(f"python-docx failed to parse document: {str(e)}")

        return "\n".join(text_content)

    @classmethod
    def parse_file(cls, file_bytes: bytes, filename: str) -> Tuple[str, Dict[str, Any]]:
        """
        Main routing parser. Detects file extension and uses PyMuPDF or python-docx.
        Returns raw text and structured analysis.
        """
        ext = os.path.splitext(filename)[1].lower()
        if ext == ".pdf":
            raw_text = cls.parse_pdf(file_bytes)
        elif ext == ".docx":
            raw_text = cls.parse_docx(file_bytes)
        else:
            raise ValueError(
                f"Unsupported file format '{ext}'. Only .pdf and .docx are supported."
            )

        analysis = cls.analyze_resume_text(raw_text, filename)
        return raw_text, analysis

    @staticmethod
    def analyze_resume_text(raw_text: str, filename: str) -> Dict[str, Any]:
        """
        Extracts key entities (email, phone, key section headings) for understanding synthesis.
        """
        # Email Extraction
        emails = re.findall(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", raw_text)

        # Phone Extraction
        phones = re.findall(r"[\+\(]?[0-9][0-9\-\s\(\)]{8,}[0-9]", raw_text)

        # Detect Common Resume Sections
        known_sections = [
            "EDUCATION",
            "EXPERIENCE",
            "WORK EXPERIENCE",
            "EMPLOYMENT",
            "SKILLS",
            "TECHNICAL SKILLS",
            "PROJECTS",
            "SUMMARY",
            "OBJECTIVE",
            "CERTIFICATIONS",
            "ACHIEVEMENTS",
            "PUBLICATIONS",
        ]
        found_sections = []
        for sec in known_sections:
            if re.search(r"\b" + re.escape(sec) + r"\b", raw_text, re.IGNORECASE):
                found_sections.append(sec)

        word_count = len(raw_text.split())
        character_count = len(raw_text)

        return {
            "filename": filename,
            "emails": list(set(emails)),
            "phones": list(set(phones)),
            "detected_sections": found_sections,
            "word_count": word_count,
            "character_count": character_count,
            "parsed_at": datetime.now().isoformat(),
        }

    @classmethod
    def generate_full_resume_understanding(
        cls, raw_text: str, analysis: Dict[str, Any], username: str = "Anonymous"
    ) -> str:
        """
        Formats a clean, comprehensive text report capturing all understanding from the resume.
        """
        divider = "=" * 80
        sub_divider = "-" * 80

        report = [
            divider,
            "                      RESUME UNDERSTANDING & PARSED REPORT",
            divider,
            f"Uploaded File     : {analysis.get('filename')}",
            f"Parsed For User   : {username}",
            f"Parsed Date & Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "Parser Engines    : PyMuPDF (PDF) / python-docx (DOCX)",
            divider,
            "",
            "1. EXTRACTED METADATA & HIGHLIGHTS",
            sub_divider,
            f"Emails Found      : {', '.join(analysis.get('emails', [])) or 'None detected'}",
            f"Phones Found      : {', '.join(analysis.get('phones', [])) or 'None detected'}",
            f"Detected Sections : {', '.join(analysis.get('detected_sections', [])) or 'General layout'}",
            f"Total Word Count  : {analysis.get('word_count')} words",
            f"Total Characters  : {analysis.get('character_count')} chars",
            "",
            "2. COMPLETE EXTRACTED TEXT FROM RESUME",
            sub_divider,
            raw_text,
            "",
            divider,
            "                            END OF RESUME REPORT",
            divider,
        ]

        return "\n".join(report)

    @classmethod
    def save_parsed_text_to_root(
        cls, full_report: str, filename_prefix: str = "parsed_resume"
    ) -> Tuple[str, str]:
        """
        Saves the parsed resume text to the root directory as required.
        Generates both a timestamped file and a latest file in root.
        """
        root_dir = settings.ROOT_DIR
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 1. Timestamped filename in root
        timestamp_filename = f"{filename_prefix}_{timestamp}.txt"
        timestamp_filename = os.path.basename(timestamp_filename)
        timestamp_filepath = os.path.join(root_dir, timestamp_filename)

        # 2. Latest canonical filename in root
        latest_filename = "parsed_resume.txt"
        latest_filepath = os.path.join(root_dir, latest_filename)

        # Write timestamped text file
        with open(timestamp_filepath, "w", encoding="utf-8") as f:
            f.write(full_report)

        # Write latest text file
        with open(latest_filepath, "w", encoding="utf-8") as f:
            f.write(full_report)

        print("[Parser] Saved parsed resume text to root directory:")
        print(f"  - {timestamp_filepath}")
        print(f"  - {latest_filepath}")

        return timestamp_filepath, latest_filepath
