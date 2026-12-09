import sys
import argparse
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import convert_dicom_to_bids as converter


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def test_discover_subjects_excludes_hidden_folders(self):
        moon = self.root / "Moon"
        moon.mkdir()
        (moon / "214").mkdir()
        (moon / "215").mkdir()
        (moon / ".DS_Store").mkdir()
        self.assertEqual(converter.discover_subjects(moon), ["214", "215"])

    def test_dry_run_selects_moon_and_flower_subject(self):
        moon = self.root / "Moon"
        flower = self.root / "Flower"
        (moon / "214").mkdir(parents=True)
        (flower / "214").mkdir(parents=True)
        mapping = self.root / "config.json"
        mapping.write_text("{}\n")
        report = self.root / "report.json"

        result = subprocess.run([
            "python3", str(Path(__file__).with_name("convert_dicom_to_bids.py")),
            "--bids-root", str(self.root / "bids"),
            "--mapping-config", str(mapping),
            "--moon-source", str(moon),
            "--flower-source", str(flower),
            "--subjects", "214",
            "--sessions", "Moon", "Flower",
            "--dry-run",
            "--report", str(report),
        ], capture_output=True, text=True)

        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(report.read_text())
        self.assertTrue(data["dry_run"])
        self.assertEqual(
            [(item["session"], item["subject"]) for item in data["tasks"]],
            [("Moon", "214"), ("Flower", "214")],
        )

    def test_missing_subject_is_not_dry_run_success(self):
        moon = self.root / "Moon"
        moon.mkdir()
        mapping = self.root / "config.json"
        mapping.write_text("{}\n")

        result = subprocess.run([
            "python3", str(Path(__file__).with_name("convert_dicom_to_bids.py")),
            "--bids-root", str(self.root / "bids"),
            "--mapping-config", str(mapping),
            "--moon-source", str(moon),
            "--subjects", "999",
            "--sessions", "Moon",
            "--dry-run",
        ], capture_output=True, text=True)

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("subject folder not found", result.stderr)

    def test_run_conversion_captures_returncode(self):
        moon = self.root / "Moon"
        subject_dir = moon / "214"
        subject_dir.mkdir(parents=True)
        fake = self.root / "dcm2bids"
        fake.write_text("#!/bin/sh\necho fake-converter-output\necho fake-error >&2\nexit 7\n")
        fake.chmod(0o755)

        args = argparse.Namespace(
            source_dirs={"Moon": moon},
            bids_root=self.root / "bids",
            mapping_config=self.root / "config.json",
            dcm2bids=str(fake),
            timeout=30,
            dcm2niix_dir=None,
        )

        result = converter.run_conversion(args, "Moon", "214")
        self.assertFalse(result["success"])
        self.assertEqual(result["returncode"], 7)
        self.assertIn("fake-converter-output", result["stdout"])
        self.assertIn("fake-error", result["stderr"])


if __name__ == "__main__":
    unittest.main()
