import docx
import fitz  # PyMuPDF


def generate_sample_docx(filepath="sample_resume.docx"):
    doc = docx.Document()
    doc.add_heading("SARAH CONNOR", level=0)
    doc.add_paragraph("Email: sarah.connor@example.com | Phone: +1-555-0199-882")
    doc.add_paragraph("San Francisco, CA | LinkedIn: linkedin.com/in/sarah-connor")

    doc.add_heading("SUMMARY", level=1)
    doc.add_paragraph(
        "Experienced Senior Software Engineer with 6+ years in full-stack development, Python, cloud architecture, and AI/ML data pipelines."
    )

    doc.add_heading("EXPERIENCE", level=1)
    doc.add_paragraph("Lead AI Developer — Cyberdyne Systems (2022 - Present)")
    p = doc.add_paragraph()
    p.add_run("• Architected end-to-end resume parser using PyMuPDF and python-docx.\n")
    p.add_run(
        "• Integrated MongoDB database for storing user metadata and parsed transcripts.\n"
    )
    p.add_run("• Reduced text extraction latency by 45%.")

    doc.add_heading("EDUCATION", level=1)
    doc.add_paragraph("B.S. in Computer Science — Stanford University (2016 - 2020)")

    doc.add_heading("SKILLS", level=1)
    doc.add_paragraph(
        "Python, PyMuPDF, python-docx, FastAPI, MongoDB, React, Docker, AWS"
    )

    doc.save(filepath)
    print(f"Generated sample DOCX: {filepath}")


def generate_sample_pdf(filepath="sample_resume.pdf"):
    doc = fitz.open()
    page = doc.new_page()

    text = """
JOHN DOE
Email: john.doe@cybertech.org | Phone: (555) 234-5678
New York, NY

PROFESSIONAL SUMMARY
Dynamic Full-Stack Developer specializing in Python backend architecture, PyMuPDF data processing pipelines, and MongoDB database design.

WORK EXPERIENCE
Senior Backend Engineer — TechCorp Inc. (2021 - Present)
- Designed high-throughput file upload and text parsing pipeline with PyMuPDF.
- Managed database schemas on MongoDB Compass storing user profile data.
- Built FastAPI microservices with JWT authentication.

Software Engineer — DataSystems LLC (2018 - 2021)
- Extracted and parsed structured text from thousands of docx and pdf documents.

EDUCATION
B.Tech in Information Technology — MIT (2014 - 2018)

TECHNICAL SKILLS
Languages: Python, JavaScript, SQL
Libraries: PyMuPDF (fitz), python-docx, PyMongo, FastAPI, Uvicorn
Databases: MongoDB Compass, PostgreSQL
"""
    point = fitz.Point(50, 50)
    page.insert_text(point, text.strip(), fontsize=11)
    doc.save(filepath)
    doc.close()
    print(f"Generated sample PDF: {filepath}")


if __name__ == "__main__":
    generate_sample_docx()
    generate_sample_pdf()
