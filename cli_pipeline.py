import os
import sys
from datetime import datetime
from resume_parser import ResumeParser
from database import get_db


def run_cli_pipeline(filepath: str, username: str = "CLI_User"):
    """
    Direct CLI runner for the resume parsing pipeline.
    Parses PDF via PyMuPDF or DOCX via python-docx, prints report, and saves to root directory.
    """
    if not os.path.exists(filepath):
        print(f"[Error] File not found: {filepath}")
        return False

    print("\n==================================================")
    print("       STARTING RESUME PARSING PIPELINE           ")
    print("==================================================")
    print(f"Target File: {filepath}")
    print(f"User       : {username}")
    print(f"Timestamp  : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("==================================================\n")

    filename = os.path.basename(filepath)

    with open(filepath, "rb") as f:
        file_bytes = f.read()

    try:
        # Step 1: Execute Parser (PyMuPDF / python-docx)
        print("[Pipeline] Step 1: Parsing file using PyMuPDF / python-docx engine...")
        raw_text, analysis = ResumeParser.parse_file(file_bytes, filename)
        print(
            f"  [OK] Success! Extracted {analysis['word_count']} words, {analysis['character_count']} characters."
        )
        print(f"  [OK] Emails found : {analysis['emails']}")
        print(f"  [OK] Phones found : {analysis['phones']}")
        print(f"  [OK] Sections     : {analysis['detected_sections']}")

        # Step 2: Build Report
        print("\n[Pipeline] Step 2: Generating full resume understanding report...")
        full_report = ResumeParser.generate_full_resume_understanding(
            raw_text, analysis, username=username
        )

        # Step 3: Save to ROOT directory
        print("\n[Pipeline] Step 3: Exporting text format to root directory...")
        timestamp_path, latest_path = ResumeParser.save_parsed_text_to_root(
            full_report, filename_prefix=f"parsed_resume_{username}"
        )
        print(f"  [OK] Created root timestamp file: {os.path.basename(timestamp_path)}")
        print(f"  [OK] Created root canonical file: {os.path.basename(latest_path)}")

        # Step 4: MongoDB Save
        print("\n[Pipeline] Step 4: Connecting to MongoDB Compass database...")
        db = get_db()
        if db.is_connected and db.resumes_collection is not None:
            resume_doc = {
                "username": username,
                "original_filename": filename,
                "analysis": analysis,
                "raw_text": raw_text,
                "full_report": full_report,
                "root_saved_filepath": latest_path,
                "created_at": datetime.now(),
            }
            res = db.resumes_collection.insert_one(resume_doc)
            print(
                f"  [OK] Saved document to MongoDB collection 'resumes' (ID: {res.inserted_id})"
            )
        else:
            print(
                "  [INFO] MongoDB Compass offline or unpingable. Text output successfully saved to root."
            )

        print("\n==================================================")
        print("   RESUME PARSING PIPELINE COMPLETE SUCCESSFULLY  ")
        print("==================================================\n")
        return True

    except Exception as e:
        print(f"\n[Pipeline Error] {str(e)}")
        return False


if __name__ == "__main__":
    if len(sys.argv) > 1:
        target_file = sys.argv[1]
        user = sys.argv[2] if len(sys.argv) > 2 else "CLI_User"
        run_cli_pipeline(target_file, username=user)
    else:
        print("Usage: python cli_pipeline.py <path_to_resume.pdf_or_docx> [username]")
