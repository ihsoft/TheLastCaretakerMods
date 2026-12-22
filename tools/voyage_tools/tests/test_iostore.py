"""UnrealPak can return success after losing a package or detecting corrupt data."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from .. import iostore
from ..paths import REPO


class NativeValidationTests(unittest.TestCase):
    def setUp(self):
        self.work = Path(self.enterContext(tempfile.TemporaryDirectory(dir=REPO / "Tmp")))
        self.expected = {"Voyage/Content/A.uasset": "01", "Voyage/Content/A.ubulk": "02"}
        self.rows = ["01, ../../../Voyage/Content/A.uasset, 1000, ExportBundleData",
                     "02, ../../../Voyage/Content/A.ubulk, 50, BulkData",
                     "06, <ContainerHeader>, 70, ContainerHeader"]
        self.log = ("LogIoStore: Display: Validation: Enabled\n"
                    "LogIoStore: Display: Dispatching 3 chunk reads (2 max at one time)\n"
                    "LogIoStore: Display: Jobs Remaining: 0\n"
                    "LogIoStore: Display: 1,120 bytes in 0.0 seconds\n")
        self.enterContext(patch.object(iostore.launch, "run_unreal_pak", side_effect=self.success))

    def success(self, *args, output, **kwargs):
        log = output
        log.mkdir(exist_ok=True)
        (log / "stderr.log").touch()
        if args[0].startswith("-ListContainer="):
            (self.work / "chunks.csv").write_text(
                "ChunkId, Filename, Size, ChunkType\n" + "\n".join(self.rows), encoding="utf-8")
            return ""
        return self.log

    def validate(self):
        return iostore.validate(Path("UE"), self.work / "A.utoc", self.work, self.expected)

    def test_zero_exit_is_insufficient(self):
        self.assertEqual(self.validate(), dict(chunks=3, bytesRead=1120))
        self.log += "LogIoStore: Warning: Read hash mismatch: Chunk 01\n"
        with self.assertRaisesRegex(ValueError, "hash mismatch"):
            self.validate()

    def test_missing_bulk_fails_even_if_all_reported_bytes_are_read(self):
        self.rows.pop(1)
        self.log = self.log.replace("3 chunk", "2 chunk").replace("1,120", "1,070")
        with self.assertRaisesRegex(ValueError, "A.ubulk"):
            self.validate()

    def test_wrong_id_under_expected_name(self):
        self.rows[0] = self.rows[0].replace("01,", "03,")
        with self.assertRaisesRegex(ValueError, "A.uasset"):
            self.validate()

    def test_truncated_read_report(self):
        self.log = self.log.replace("1,120", "1,119")
        with self.assertRaisesRegex(ValueError, "Unconfirmed"):
            self.validate()
