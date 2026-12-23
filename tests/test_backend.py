"""Unit and service-layer tests for Student Registry backend.

Runs cleanly with either:
    python -m unittest discover -s tests -v
or:
    pytest -v
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fastapi import HTTPException
from pydantic import ValidationError

from backend.config import Settings
from backend.database import check_database_health, init_database
from backend.main import create_app
from backend.repository import StudentRepository
from backend.schemas import StudentCreate, StudentUpdate, compute_grade
from backend.services import StudentService


class TestStudentSchemas(unittest.TestCase):
    def test_compute_grade_bands(self) -> None:
        self.assertEqual(compute_grade(100), "A+")
        self.assertEqual(compute_grade(90), "A+")
        self.assertEqual(compute_grade(85), "A")
        self.assertEqual(compute_grade(70), "B")
        self.assertEqual(compute_grade(60), "C")
        self.assertEqual(compute_grade(59), "F")
        self.assertEqual(compute_grade(0), "F")

    def test_normalizes_id_name_and_email(self) -> None:
        student = StudentCreate(
            id="s099",
            name="  riya   sharma ",
            age=21,
            course="  Gen AI ",
            marks=91,
            email="RIYA.SHARMA@Example.COM",
        )
        self.assertEqual(student.id, "S099")
        self.assertEqual(student.name, "Riya Sharma")
        self.assertEqual(student.course, "Gen AI")
        self.assertEqual(student.email, "riya.sharma@example.com")

    def test_rejects_invalid_name_and_marks(self) -> None:
        with self.assertRaises(ValidationError):
            StudentCreate(
                id="S099",
                name="Riya123",
                age=21,
                course="Python",
                marks=80,
                email="riya@example.com",
            )
        with self.assertRaises(ValidationError):
            StudentCreate(
                id="S099",
                name="Riya Sharma",
                age=21,
                course="Python",
                marks=101,
                email="riya@example.com",
            )

    def test_update_forbids_unknown_fields(self) -> None:
        with self.assertRaises(ValidationError):
            StudentUpdate(unknown_field="oops")  # type: ignore[call-arg]


class TestStudentServiceAndDatabase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmpdir.name) / "test_students.db"
        self.seed_path = Path(__file__).resolve().parent.parent / "data" / "seed_students.json"
        init_database(self.db_path, self.seed_path)
        self.repo = StudentRepository(self.db_path)
        self.service = StudentService(self.repo)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def test_seed_initialization_is_idempotent(self) -> None:
        ok, count = check_database_health(self.db_path)
        self.assertTrue(ok)
        self.assertEqual(count, 12)
        inserted_again = init_database(self.db_path, self.seed_path)
        self.assertEqual(inserted_again, 0)

    def test_crud_lifecycle(self) -> None:
        created = self.service.create_student(
            StudentCreate(
                id="S099",
                name="Aarav Nair",
                age=22,
                course="Gen AI",
                marks=94,
                email="aarav.nair@example.com",
            )
        )
        self.assertEqual(created.id, "S099")
        self.assertEqual(created.grade, "A+")
        self.assertTrue(created.passed)

        fetched = self.service.get_student("s099")
        self.assertEqual(fetched.name, "Aarav Nair")

        updated = self.service.update_student("S099", StudentUpdate(marks=75))
        self.assertEqual(updated.marks, 75)
        self.assertEqual(updated.grade, "B")
        self.assertEqual(updated.name, "Aarav Nair")

        self.service.delete_student("S099")
        with self.assertRaises(HTTPException) as ctx:
            self.service.get_student("S099")
        self.assertEqual(ctx.exception.status_code, 404)

    def test_duplicate_id_and_email_raise_409(self) -> None:
        with self.assertRaises(HTTPException) as ctx_id:
            self.service.create_student(
                StudentCreate(
                    id="S001",
                    name="Duplicate Id",
                    age=20,
                    course="Python",
                    marks=80,
                    email="unique.user@example.com",
                )
            )
        self.assertEqual(ctx_id.exception.status_code, 409)

        with self.assertRaises(HTTPException) as ctx_email:
            self.service.create_student(
                StudentCreate(
                    id="S900",
                    name="Duplicate Email",
                    age=20,
                    course="Python",
                    marks=80,
                    email="diya.patel@example.com",
                )
            )
        self.assertEqual(ctx_email.exception.status_code, 409)

    def test_filter_sort_and_pagination(self) -> None:
        page = self.service.list_paginated(
            course="Gen AI",
            sort_by="marks",
            order="desc",
            page=1,
            limit=2,
        )
        self.assertEqual(page.total, 3)
        self.assertEqual(len(page.items), 2)
        self.assertTrue(page.has_next)
        self.assertFalse(page.has_prev)
        self.assertGreaterEqual(page.items[0].marks, page.items[1].marks)

        grade_f = self.service.list_paginated(grade="F")
        self.assertTrue(all(s.marks < 60 for s in grade_f.items))

        with self.assertRaises(HTTPException) as ctx:
            self.service.list_paginated(min_marks=90, max_marks=50)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_analytics_summary(self) -> None:
        summary = self.service.get_analytics()
        self.assertEqual(summary.total_students, 12)
        self.assertEqual(summary.total_courses, 5)
        self.assertIsNotNone(summary.top_scorer)
        self.assertEqual(sum(g.count for g in summary.grade_distribution), 12)
        self.assertAlmostEqual(
            sum(c.student_count for c in summary.courses),
            12,
        )

    def test_csv_export_and_import_dry_run_then_commit(self) -> None:
        exported = self.service.export_csv(course="Gen AI")
        self.assertIn("id,name,age,course,marks,grade,passed,email", exported)
        self.assertIn("Gen AI", exported)

        payload = (
            "id,name,age,course,marks,email\n"
            "S201,Tara Bose,21,Gen AI,88,tara.bose@example.com\n"
            "S001,Dup Id,20,Python,70,dup@example.com\n"
            "S202,Bad123,20,Python,70,bad@example.com\n"
        ).encode("utf-8")

        dry = self.service.import_csv(payload, dry_run=True)
        self.assertTrue(dry.dry_run)
        self.assertEqual(dry.total_rows, 3)
        self.assertEqual(dry.valid_rows, 1)
        self.assertEqual(dry.imported_count, 0)
        self.assertEqual(dry.skipped_count, 2)

        committed = self.service.import_csv(payload, dry_run=False)
        self.assertFalse(committed.dry_run)
        self.assertEqual(committed.imported_count, 1)
        self.assertEqual(self.service.get_student("S201").name, "Tara Bose")

    def test_app_factory_registers_v1_routes(self) -> None:
        app = create_app(
            Settings(database_path=self.db_path, seed_file_path=self.seed_path)
        )
        route_paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/health", route_paths)
        self.assertIn("/api/v1/students", route_paths)
        self.assertIn("/api/v1/students/{student_id}", route_paths)
        self.assertIn("/api/v1/students/export/csv", route_paths)
        self.assertIn("/api/v1/students/import/csv", route_paths)
        self.assertIn("/api/v1/analytics/summary", route_paths)


if __name__ == "__main__":
    unittest.main()
