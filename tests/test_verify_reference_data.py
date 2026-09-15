from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path

from scripts.verify_reference_data import verify_manifest


class ReferenceDataVerificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.reference_root = Path(self.temporary.name)
        self.resource = self.reference_root / "genomes" / "test.fa"
        self.resource.parent.mkdir(parents=True)
        self.resource.write_bytes(b">chr1\nACGT\n")
        checksum = hashlib.sha256(self.resource.read_bytes()).hexdigest()
        self.manifest = {
            "schema_version": 1,
            "release_id": "test",
            "resources": [
                {
                    "id": "genome.test",
                    "files": [
                        {
                            "path": "genomes/test.fa",
                            "entry_type": "file",
                            "size": self.resource.stat().st_size,
                            "checksum_status": "verified",
                            "sha256": checksum,
                        }
                    ],
                }
            ],
        }

    def test_valid_resource_passes(self) -> None:
        report = verify_manifest(self.manifest, self.reference_root)

        self.assertTrue(report["valid"])
        self.assertEqual([], report["issues"])

    def test_checksum_drift_is_reported(self) -> None:
        self.resource.write_bytes(b">chr1\nTGCA\n")

        report = verify_manifest(self.manifest, self.reference_root)

        self.assertFalse(report["valid"])
        self.assertIn("RESOURCE_CHECKSUM_MISMATCH", {issue["code"] for issue in report["issues"]})

    def test_unsafe_path_is_rejected(self) -> None:
        self.manifest["resources"][0]["files"][0]["path"] = "../outside.fa"

        report = verify_manifest(self.manifest, self.reference_root)

        self.assertFalse(report["valid"])
        self.assertIn("RESOURCE_PATH_UNSAFE", {issue["code"] for issue in report["issues"]})

    def test_pending_checksum_can_be_required(self) -> None:
        entry = self.manifest["resources"][0]["files"][0]
        entry["checksum_status"] = "pending"
        entry["sha256"] = None

        report = verify_manifest(self.manifest, self.reference_root, require_complete=True)

        self.assertFalse(report["valid"])
        self.assertIn("RESOURCE_CHECKSUM_PENDING", {issue["code"] for issue in report["issues"]})


if __name__ == "__main__":
    unittest.main()

