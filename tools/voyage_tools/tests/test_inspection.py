"""Strict reader contracts without a game installation or a CLR."""

import json
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from ..inspection import AssetReader


class StrictInspectionTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(FatalObjectSerializationErrors=False)
        serializer = SimpleNamespace(SerializeObject=lambda seq: json.dumps(list(seq)))
        self.enterContext(patch.dict(sys.modules, {
            "CUE4Parse": SimpleNamespace(Globals=self.settings),
            "Newtonsoft.Json": SimpleNamespace(JsonConvert=serializer),
            "System": SimpleNamespace(Exception=RuntimeError),
        }))
        self.file = SimpleNamespace(Path="Voyage/Content/A.uasset", IsUePackage=True)
        files = type("Files", (dict,), {"ContainsKey": dict.__contains__})({self.file.Path: self.file})
        self.reader = AssetReader(SimpleNamespace(steam_build_id="42"), self, [SimpleNamespace(Files=files)],
                                  "mapping", ["stock.utoc"])
        self.objects = [{"Type": "A"}, None, {"Type": "C"}]

    def LoadPackage(self, file):
        return SimpleNamespace(Name="/Game/A", ExportMapLength=len(self.objects), GetExports=self.get_exports)

    def get_exports(self, start=0, count=None):
        objects = self.objects[start:start + count] if count is not None else self.objects
        for obj in objects:
            if obj is None and self.settings.FatalObjectSerializationErrors:
                raise RuntimeError("unreadable")
            yield obj or {"Type": "Incomplete"}

    def test_strict_read_preserves_ordinals_and_restores_ordinary_load(self):
        result = self.reader.inspect(self.file.Path)
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.exports, {0: {"Type": "A"}, 2: {"Type": "C"}})
        self.assertEqual([issue.ordinal for issue in result.issues], [1])
        self.assertFalse(self.settings.FatalObjectSerializationErrors)
        self.assertEqual(self.reader.load("/Game/A").objects[1]["Type"], "Incomplete")

    def test_interrupted_read_restores_process_policy(self):
        with patch.object(self, "LoadPackage", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.reader.inspect(self.file.Path)
        self.assertFalse(self.settings.FatalObjectSerializationErrors)

    def test_load_failure_is_distinct_from_empty_package(self):
        self.settings.FatalObjectSerializationErrors = True
        with patch.object(self, "LoadPackage", side_effect=RuntimeError("header")):
            failed = self.reader.inspect(self.file.Path)
        self.assertEqual(failed.status, "failed")
        self.assertIsNone(failed.declared_exports)
        self.assertIsNone(failed.issues[0].ordinal)
        self.objects = []
        empty = self.reader.inspect(self.file.Path)
        self.assertEqual(empty.status, "empty")
        self.assertEqual(empty.declared_exports, 0)
        self.assertTrue(self.settings.FatalObjectSerializationErrors)
