"""Check source-response counting and privacy on a small independently known archive."""

import importlib.util
import io
import json
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory

import openpyxl

source = Path(__file__).resolve().parents[1] / "audit_problem_archive.py"
spec = importlib.util.spec_from_file_location("source_audit", source)
source_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(source_audit)


class SourceAuditTest(unittest.TestCase):
    def test_duplicate_worksheets_do_not_inflate_workload_or_publish_rows(self):
        book = openpyxl.Workbook()
        first = book.active
        headers = ["ID", "ID number", "Course no.", "CRN", "Major", "Class",
                   "Completion time", "Type of restriction error"]
        first.append(headers)
        first.append([1, "PRIVATE-STUDENT-A", "EECE 490", "PRIVATE-CRN-A",
                      "ECE", "E4", "2026-08-01", "capacity"])
        first.append([2, "PRIVATE-STUDENT-B", "EECE 350", "PRIVATE-CRN-B",
                      "ECE", "E3", "2026-08-01", "capacity"])
        copied = book.create_sheet("Course copy")
        copied.append(headers)
        copied.append(list(next(first.iter_rows(min_row=2, max_row=2, values_only=True))))
        copied.append([3, "PRIVATE-STUDENT-A", "EECE 490", "PRIVATE-CRN-C",
                       "ECE", "E4", "2026-08-02", "capacity"])
        stream = io.BytesIO()
        book.save(stream)
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "source.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.writestr("202710/Fall registration.xlsx", stream.getvalue())
            report = source_audit.audit(archive)
        self.assertEqual(report["terms"]["202710"]["source_form_responses"], 3)
        self.assertEqual(report["terms"]["202710"]["distinct_recorded_student_ids"], 2)
        self.assertEqual(report["source_files"][0]["duplicate_response_occurrences_not_recounted"], 1)
        self.assertTrue(report["representative_request"]["requested_crn_recorded"])
        self.assertNotIn("PRIVATE-STUDENT", json.dumps(report))
        self.assertNotIn("PRIVATE-CRN", json.dumps(report))

    def test_wrong_archive_is_refused(self):
        with TemporaryDirectory() as folder:
            archive = Path(folder) / "unrelated.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.writestr("README.txt", "No department forms")
            with self.assertRaises(ValueError):
                source_audit.audit(archive)


if __name__ == "__main__":
    unittest.main()
