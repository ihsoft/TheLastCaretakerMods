"""Regression cases for unsafe field attribution and reverse lookup."""

import json
import sqlite3
import struct
from types import SimpleNamespace
import unittest

from tools.asset_nav import flow, native_fields as fields, registration


def rows(*instructions):
    return [(i, 1, *text.split(" ", 1)) for i, text in enumerate(instructions)]


def member(name="Count", offset=64, width=4, owner="Base", typ="Int", **extra):
    return dict(owner=owner, name=name, type=typ, byteOffset=hex(offset), width=width, **extra)


class NativeFieldTests(unittest.TestCase):
    def setUp(self):
        self.method = dict(owner="Child", name="Update", native=True, static=False,
                           signature="decoded", returnType="void", access="private", blueprintCallable=False,
                           parameters=[dict(name="Other", type="Object<Child>", out=False, reference=False)])
        self.classes = {k: SimpleNamespace(parent=v) for k, v in
                        (("Base", None), ("Child", "Base"), ("Panel", None))}
        self.layout = [member()]
        self.objects = {}

    def trace(self, code, part="target"):
        lookup = fields.Fields({(f["owner"], f["name"]): f for f in self.layout}, self.classes, self.objects)
        inputs = fields._inputs(self.method, part)
        return list(lookup.accesses(SimpleNamespace(rva=hex), code, flow.origins(code), inputs, part))

    def test_same_offset_is_not_enough_and_wrapper_frame_is_not_a_parameter(self):
        code = rows("mov rbx, rcx", "lea rdi, [rcx + 0x40]", "mov eax, dword ptr [rdx + 0x40]",
                    "mov dword ptr [rdi], eax", "call 0x70", "mov eax, dword ptr [rdx + 0x40]",
                    "mov eax, dword ptr [rcx + 0x40]", "cmp byte ptr [rbx + 0x40], 0",
                    "mov eax, dword ptr [rbx + rsi*4 + 0x40]", "inc dword ptr [rbx + 0x40]")
        hits = self.trace(code)
        self.assertEqual([(x["siteRva"], x["access"]) for x in hits],
                         [("0x2", "read"), ("0x3", "write"), ("0x9", "read-write")])
        self.assertEqual(hits[0]["source"]["parameter"], "Other")
        self.assertEqual(hits[0]["field"]["owner"], "Base")
        self.assertEqual(self.trace(code, "thunk"), [dict(h, part="thunk") for h in hits[1:]])
        self.layout.append(member("Collision", owner="Child"))
        self.assertEqual(self.trace(code), [])

    def test_one_typed_pointer_load_requires_a_unique_origin(self):
        self.layout += [member("Widget", 32, 8, "Base", "Object"), member("State", 64, 4, "Panel")]
        code = rows("mov rdi, qword ptr [rcx + 0x20]", "je 0x3", "test rdi, rdi",
                    "mov eax, dword ptr [rdi + 0x40]")
        self.assertEqual(len(self.trace(code)), 1)
        self.objects["Base", "Widget"] = "Panel"
        first, second = self.trace(code)
        self.assertEqual(second["source"]["field"], first["field"])
        self.assertEqual(second["field"]["name"], "State")
        code[2] = (2, 1, "mov", "rdi, rdx")
        self.assertEqual(self.trace(code), [first])

    def test_bool_uses_generated_setter_not_element_size_or_an_adjacent_bit(self):
        data = bytearray(64)
        struct.pack_into("<HH2xQ", data, 50, 1, 144, 1000)
        setter = rows("or byte ptr [rcx + 0x48], 4", "ret ")
        image = SimpleNamespace(ro=registration._Section(0, len(data), data), instructions=lambda *_: setter)
        self.assertEqual(fields._boolean(image, 0, False), (72, 1, 4))
        self.assertIsNone(fields._boolean(image, 0, True))
        setter[0] = (0, 1, "or", "byte ptr [rcx + 0x48], 6")
        self.assertIsNone(fields._boolean(image, 0, False))
        self.layout = [member("A", 72, 1, typ="Bool", bitMask="0x4"),
                       member("B", 72, 1, typ="Bool", bitMask="0x8")]
        code = rows("movzx eax, byte ptr [rcx + 0x48]", "test byte ptr [rcx + 0x48], 4",
                    "and byte ptr [rcx + 0x48], 0xf7", "or byte ptr [rcx + 0x48], 0xc")
        self.assertEqual([(s["field"]["name"], s["access"]) for s in self.trace(code)],
                         [("A", "read"), ("B", "write")])

    def test_field_lookup_distinguishes_no_layout_from_no_hits_and_filters_both_directions(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.execute("CREATE TABLE class_methods(owner,name,declaration)")
        db.execute("INSERT INTO class_methods VALUES (?,?,?)", ("Child", "Update", json.dumps(self.method)))
        hits = self.trace(rows("inc dword ptr [rcx + 0x40]", "cmp dword ptr [rcx + 0x40], 0"))
        fields.store(db, {("Base", "Count"): member()}, [("Child", "Update", h) for h in hits])
        self.assertEqual(fields.for_field(db, [], None, 1)["status"], "no-declaration")
        self.assertEqual(fields.for_field(db, [member("Unknown")], None, 1)["status"], "no-layout")
        self.assertEqual(fields.for_field(db, self.layout * 2, None, 1)["status"], "ambiguous")
        reads = fields.for_field(db, self.layout, "read", 1)
        self.assertTrue(reads["truncated"])
        self.assertEqual(reads["total"], 2)
        write, = fields.for_field(db, self.layout, "write", 1)["results"]
        self.assertFalse(write["method"]["blueprintCallable"])
        self.assertEqual(write["access"], "read-write")
        self.assertEqual(fields.for_method(db, "Child", "Update", 2)["results"], hits)
        fields.store(db, {("Base", "Count"): member()}, [])
        empty = fields.for_field(db, self.layout, None, 1)
        self.assertEqual((empty["status"], empty["total"]), ("indexed", 0))

    def test_constant_bool_store_is_distinct_from_a_test_or_register_store(self):
        self.layout = [member("State", 72, 1, typ="Bool"), member("Flag", 73, 1, typ="Bool", bitMask="0x4")]
        hits = self.trace(rows("mov byte ptr [rcx + 0x48], 1", "mov byte ptr [rcx + 0x48], 0",
                               "cmp byte ptr [rcx + 0x48], 0", "mov byte ptr [rcx + 0x48], dl",
                               "or byte ptr [rcx + 0x49], 4", "and byte ptr [rcx + 0x49], 0xfb"))
        values = [fields._evidence(json.dumps(h)).get("writtenValue") for h in hits]
        self.assertEqual(values, [True, False, None, None, True, False])
