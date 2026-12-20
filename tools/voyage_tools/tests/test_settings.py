"""Distributed INI contracts shared by authoring and packaging."""
import json
from pathlib import Path
import tempfile
import unittest

from .. import read_settings, validate_settings
from ..paths import REPO


class SettingsTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=REPO / "Tmp")))
        self.schema, self.ini = root / "schema.json", root / "defaults.ini"

    def load(self, declarations, text):
        self.schema.write_text(json.dumps(dict(schemaVersion=2, settings=declarations)))
        self.ini.write_bytes(text.encode("utf-8"))
        return read_settings(self.schema, self.ini)

    def test_decoded_values_are_independent_of_fallbacks(self):
        values = self.load([
            dict(id="Lower", type="number", default=-2, minimum=-3),
            dict(key="Upper", type="number", default=2, maximum=3),
            dict(runtimeName="Free", type="number", default=1),
            dict(id="Single", type="number", default=0, storage="float"),
            dict(id="Enabled", type="boolean", default=False),
            dict(id="Mode", type="string", default='fallback # = "quoted"'),
            dict(id="Empty", type="string", default="")],
            '\ufeffLower=-3\r\nUpper=+3\nFree=-1.25e2\nSingle=+1.5\nEnabled=TrUe\n'
            r'Mode="ini # = \"quoted\" \\ path" # comment' + '\nEmpty=""')
        self.assertEqual([row.value for row in values], [-3, 3, -125, 1.5, True, 'ini # = "quoted" \\ path', ""])
        self.assertEqual(values[5].default, 'fallback # = "quoted"')
        self.assertEqual(values[3].storage, "float")
        self.assertEqual((values[0].minimum, values[1].maximum), (-3, 3))
        self.assertEqual([row.key for row in values], [row.runtime_name for row in values])

    def test_groups_and_packaged_content(self):
        item = dict(id="Speed", type="number", default=1, field="Controls::Speed")
        self.schema.write_text(json.dumps(dict(schemaVersion=2, groups=[dict(id="A-B", settings=[item])])))
        self.assertEqual(validate_settings(self.schema, self.ini, content=b"Speed=2")["settingsCount"], 1)
        with self.assertRaises(ValueError):
            self.load([dict(item, runtimeName="Other")], "Speed=2")

    def test_same_keys_can_have_opposite_constraints_in_different_sections(self):
        self.schema.write_text(json.dumps({
            "schemaVersion": 2,
            "settings": [{"id": "Enabled", "type": "boolean", "default": False}],
            "sections": [{
                "settings": [{"id": "Start", "type": "number"}, {"id": "Stop", "type": "number"}],
                "rules": [{"pattern": ".+:In", "lessThan": ["Start", "Stop"]},
                          {"pattern": ".+:Out", "lessThan": ["Stop", "Start"]}]
            }]
        }))
        prefix = b"Enabled=true\n[A#1:In] # comment\nStart=10\nStop=90\n"
        output = b"[A#1:Out]\nStart=80\nStop=20\n"
        rows = read_settings(self.schema, self.ini, content=prefix + output)
        self.assertEqual([(row.section, row.value) for row in rows if row.key == "Start"],
                         [("A#1:In", 10), ("A#1:Out", 80)])
        for invalid, reason in [(output.replace(b"80", b"20"), "A#1:Out.*Stop < Start"),
                                (output.replace(b"Stop=20", b""), "A#1:Out.*Stop"),
                                (output.replace(b"Out", b"In"), "duplicate INI section"),
                                (output.replace(b"Out", b"Other"), "A#1:Other")]:
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, reason):
                validate_settings(self.schema, self.ini, content=prefix + invalid)

    def test_integer_consumer_rejects_fractional_and_out_of_range_values(self):
        item = dict(id="Slot", type="number", storage="int32", default=-1)
        self.assertEqual(self.load([item], "Slot=3.0")[0].value, 3)
        for raw in ("0.5", "2147483648", "-2147483649"):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, "int32.*Slot"):
                self.load([item], "Slot=" + raw)

    def test_invalid_schema(self):
        base = dict(id="Value", type="number", default=1)
        for change in (dict(default=None), dict(default=True), dict(default="1"), dict(minimum=None),
                       dict(maximum=False), dict(minimum="0"), dict(minimum=2, maximum=1), dict(default=4, maximum=3),
                       dict(type="boolean", default=1), dict(type="string", default=False), dict(storage="long")):
            raw = {"boolean": "true", "string": '"x"'}.get(change.get("type"), "2")
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.load([dict(base, **change)], "Value=" + raw)
        with self.assertRaises(ValueError):
            self.load([dict(id="Value", type="number")], "Value=1")
        with self.assertRaisesRegex(ValueError, "runtimeName"):
            self.load([dict(base, runtimeName="Shared"), dict(base, id="Other", runtimeName="shared")],
                      "Value=1\nOther=2")
        for prefix in ("", '"schemaVersion":1,', '"schemaVersion":2,'):
            default = "1e-9999" if ":2" in prefix else "1"
            self.schema.write_text("{" + prefix + '"settings":[{"id":"Value","type":"number","default":'
                                   + default + "}]}")
            with self.assertRaises(ValueError):
                validate_settings(self.schema, self.ini, content=b"Value=1")

    def test_invalid_ini(self):
        for kind, default, texts in [
            ("string", "x", ["Value=x", 'Value="x', r'Value="x\q"', 'Value="x" junk']),
            ("boolean", True, ["Value=true ; false", "Value=1"]),
            ("number", 1, ["Value=1e-9999", "Value=1e9999", "Value=1 junk", "Value=1\nOther=2",
                           "value=1", "Other=1", "Value=1\nValue=2"])]:
            for text in texts:
                with self.subTest(text=text), self.assertRaises(ValueError):
                    self.load([dict(id="Value", type=kind, default=default)], text)
        for text, constraints in [("4", dict(maximum=3)), ("3.5e38", dict(storage="float")),
                                  ("1e-46", dict(storage="float")),
                                  ("0.100000003", dict(storage="float", minimum=0.100000003))]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.load([dict(id="Value", type="number", default=1, **constraints)], "Value=" + text)
