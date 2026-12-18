"""Regression checks for native evidence that can be mistaken for runtime facts."""

import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import behavior, delegates, dispatch
from tools.asset_nav.flow import Flow, Value
from tools.asset_nav.registration import UnsupportedRegistration


def rows(*instructions):
    return [(i, 1, *text.split(" ", 1)) for i, text in enumerate(instructions)]


class EvidenceTests(unittest.TestCase):
    def test_frame_increment_allows_scheduled_moves_but_not_virtual_calls_or_changed_flags(self):
        prefix = rows("mov rax, qword ptr [rdx + 0x20]", "xor r9d, r9d", "test rax, rax",
                      "mov rbx, r8", "setne r9b", "add r9, rax", "mov qword ptr [rdx + 0x20], r9")
        self.assertEqual(dispatch.transfer(prefix + [(7, 5, "jmp", "0x200")]), (7, "jmp", 512))
        self.assertIsNone(dispatch.transfer(prefix + rows("call qword ptr [rax + 8]")))
        self.assertIsNone(dispatch.transfer(prefix + rows("mov rax, qword ptr [rcx]", "call 0x200")))
        for other in ("test rcx, rcx", "mov rax, r8", "jmp 0x200"):
            self.assertIsNone(dispatch.transfer(prefix[:3] + rows(other) + prefix[4:] + rows("call 0x200")))

    def test_shared_target_has_no_unique_call_name(self):
        image = SimpleNamespace(bounds=lambda x: (x, x+3), rva=hex,
                                instructions=lambda *_: rows("call 0x10", "call rax", "call 0x20"))
        result = dispatch.calls(image, 0, {16: [("A", "Run"), ("B", "Run")], 32: [("B", "Done")]})
        self.assertEqual((result["directCalls"], result["indirectCalls"]), (2, 1))
        self.assertEqual([m["name"] for m in result["callMatches"]], ["Done"])

    def test_getter_result_must_feed_event_member_and_null_branch_must_skip_site(self):
        key = ("Owner", "GetSource")
        methods = {key: dict(returnType="Object<Source>", parameters=[dict(type="Enum<EKind, Byte>")])}
        before = rows("mov dl, 1", "mov rcx, rdi", "call 0x10", "mov rdi, rax", "test rax, rax", "je 0x80")
        def lookup(after=60, reg="rdi", targets=(key,)):
            return delegates._guard(before, after, reg, {16: targets}, methods, {"EKind": {1: "First"}})
        self.assertEqual(lookup()["argument"]["name"], "First")
        self.assertIsNone(lookup(after=129))
        self.assertIsNone(lookup(reg="rbx"))
        self.assertIsNone(lookup(targets=(key, ("Other", "GetSource"))))

    def test_remove_needs_the_pair_comparison_and_count_change(self):
        remove = rows("mov rbx, r8", "mov rsi, rdx", "mov r14, rcx", "cmp qword ptr [rdi + 8], rbx",
                      "cmp rsi, rax", "add rdi, 0x10", "sar rdi, 4", "dec dword ptr [r14 + 8]")
        self.assertEqual(delegates._operation(remove), "remove")
        self.assertIsNone(delegates._operation(remove[:-1]))
        self.assertIsNone(delegates._operation(remove[:4] + remove[5:]))


class DelegateTests(unittest.TestCase):
    def setUp(self):
        self.image = SimpleNamespace(code=SimpleNamespace(base=0), relative=lambda _: 12,
                                     ro=SimpleNamespace(name=lambda _: "Changed"), rva=hex)

    def test_reverse_lookup_follows_an_address_prepared_before_the_name_call(self):
        code = rows("call 0xa0", "lea rdx, [rip + 0x80]", "lea rcx, [rsp + 0xb0]",
                    "lea rbx, [rax + 0x108]", "call 0x40", "mov rdx, rdi", "mov rcx, rbx",
                    "mov r8, qword ptr [rax]", "call 0x60")
        def lookup():
            return delegates._direct(self.image, Flow(code), 8, {"0x40"}, {"Changed"})
        self.assertEqual(lookup(), (("Changed", 1), Value("call", 0, 0x108), "rdi"))
        code[2] = (2, 1, "jne", "0x4")
        self.assertIsNone(lookup())  # Two paths can supply different callback names.

    def test_earlier_receiver_call_survives_reuse_but_not_clobbers_or_joins(self):
        code = rows("mov rdi, qword ptr [rax + 8]", "mov rcx, rdi", "call 0x40",
                    "call 0x80", "lea rcx, [rdi + 0x100]", "call 0x60")
        key = ("Source", "Count")
        def source():
            flow = Flow(code)
            return flow.source(5, flow.before(5, "rcx"), {64: [key]}, {key: {"static": False}}, self.image)
        self.assertEqual(source()["receiverType"], "Source")
        for op, arg in (("mov", "edi, eax"), ("mov", "rdi, rax"), ("je", "0x4")):
            code[3] = (3, 1, op, arg)
            self.assertIsNone(source())

    def test_inline_removal_needs_a_matching_branch_and_the_same_array(self):
        code = rows("lea rdx, [rip + 0x80]", "lea r14, [rsi + 0x90]", "call 0x40",
                    "mov r12, qword ptr [r14]", "movsxd rbp, dword ptr [r14 + 8]",
                    "mov rdi, r12", "mov rbx, qword ptr [rax]", "shl rbp, 4",
                    "cmp qword ptr [rdi + 8], rbx", "jne 0xe", "mov rcx, rdi", "call 0x70",
                    "cmp rsi, rax", "je 0x12", "add rdi, 0x10", "cmp rdi, rbp", "jne 0x8",
                    "jmp 0x16", "sub rdi, r12", "sar rdi, 4", "call 0x80", "dec dword ptr [r14 + 8]")
        def lookup():
            return delegates._inline(self.image, Flow(code), 11, {"0x40"}, {"Changed"})
        self.assertEqual(lookup()[-1], 21)
        for index, op, arg in ((13, "je", "0x16"), (3, "mov", "r12, qword ptr [r15]"),
                               (21, "dec", "dword ptr [r15 + 8]")):
            saved = code[index]
            code[index] = (index, 1, op, arg)
            self.assertIsNone(lookup())
            code[index] = saved

    def test_receiver_field_requires_an_unchanged_base_and_unambiguous_layout(self):
        code = rows("mov rbx, qword ptr [rdi + 0x88]", "call 0x50", "mov rdx, rdi", "call 0x70")
        self.assertEqual(Flow(code).receiver_field(3, Value("load", 0), "rdi"), 136)
        code[1] = (1, 1, "mov", "rdi, rax")
        self.assertIsNone(Flow(code).receiver_field(3, Value("load", 0), "rdi"))
        mappings = SimpleNamespace(classes={n: SimpleNamespace(parent=None) for n in ("A", "B", "Widget")})
        fields = {("Widget", 32): "Clicked"}
        pointers = {("A", 136): ("Button", "Widget"), ("B", 136): ("OtherButton", "Widget")}
        self.assertIsNone(delegates._candidate(["A", "B"], mappings, pointers, fields, 136, 32))
        hit = delegates._candidate(["A"], mappings, pointers, fields, 136, 32)
        self.assertEqual(hit["event"], "Clicked")

    def test_join_may_target_the_load_but_cannot_bypass_it_or_replace_the_receiver(self):
        code = rows("je 0x1", "mov rbx, qword ptr [rdi + 0x88]", "mov rdx, rdi", "call 0x70")
        def offset():
            return Flow(code).receiver_field(3, Value("load", 1), "rdi")
        self.assertEqual(offset(), 136)
        code[0] = (0, 1, "je", "0x2")
        self.assertIsNone(offset())
        code[0] = (0, 1, "je", "0x1")
        code[1] = (1, 1, "mov", "rdi, qword ptr [rdi + 0x88]")
        self.assertIsNone(offset())

    def test_weak_resolver_needs_serial_and_index_checks_with_shared_null_return(self):
        code = rows("mov r9d, dword ptr [rcx + 4]", "test r9d, r9d", "je 0xa",
                    "mov eax, dword ptr [rcx]", "test eax, eax", "js 0xa",
                    "cmp dword ptr [r8 + 0x10], r9d", "jne 0xa",
                    "mov rax, qword ptr [r8 + 8]", "ret ", "xor eax, eax", "ret ")
        self.assertTrue(delegates._weak_getter(code))
        for index, op, arg in ((5, "js", "0xb"), (6, "cmp", "r8d, eax"),
                               (7, "jne", "0x8"), (10, "mov", "eax, 1")):
            changed = code.copy()
            changed[index] = (index, 1, op, arg)
            self.assertFalse(delegates._weak_getter(changed))

    def test_weak_resolver_argument_must_address_an_unchanged_receiver_field(self):
        code = rows("lea rbx, [rdi + 0x48]", "mov rcx, rbx", "call 0x30",
                    "mov rsi, rax", "mov rdx, rdi", "call 0x70")
        self.assertEqual(Flow(code).weak_field(5, 2, "rdi"), 72)
        self.assertIsNone(Flow(code).weak_field(5, 2, "r12"))
        for index, op, arg in ((0, "mov", "rbx, qword ptr [rdi + 0x48]"),
                               (1, "mov", "ecx, ebx"), (3, "mov", "dil, al"), (3, "je", "0x4")):
            changed = code.copy()
            changed[index] = (index, 1, op, arg)
            self.assertIsNone(Flow(changed).weak_field(5, 2, "rdi"))

    def test_only_an_unambiguous_counterpart_supplies_an_independent_hint(self):
        add = dict(operation="addUnique", memberOffset="0x10", siteRva="0x20", eventOwner="A", event="Updated")
        remove = dict(operation="remove", memberOffset="0x10", siteRva="0x90")
        def reject(*sites, owners=("Widget",)):
            delegates._counterparts({"Changed": sites}, {"Changed": owners})
            for site in sites:
                self.assertNotIn("counterpartHint", site)
        reject(add, remove, dict(add, siteRva="0x30"))
        reject(add, remove, owners=("Widget", "Other"))
        reject(add, dict(remove, memberOffset="0x18"))
        reject(add, dict(remove, eventCandidate=dict(eventOwner="B", event="Updated")))
        reject(dict(add, source=dict(argument=dict(value=1))), dict(remove, source=dict(argument=dict(value=2))))
        reject(dict(add, weakReference=dict(receiverFieldOffset="0x10")),
               dict(remove, weakReference=dict(receiverFieldOffset="0x20")))
        delegates._counterparts({"Changed": [add, remove]}, {"Changed": {"Widget"}})
        self.assertEqual(add["counterpartHint"]["siteRva"], "0x90")
        self.assertNotIn("event", add["counterpartHint"])
        self.assertEqual(remove["counterpartHint"]["event"], "Updated")
        self.assertNotIn("event", remove)
        self.assertNotIn("eventCandidate", remove)


class OriginTests(unittest.TestCase):
    def setUp(self):
        self.key = ("Panel", "SetSource")
        self.arg = dict(name="Input", type="Object<Inventory>", out=False, reference=False)
        self.method = dict(owner="Panel", signature="decoded", static=False, parameters=[self.arg], returnType="void")
        self.methods = {self.key: self.method}

    def test_parameter_survives_calls_and_loops_only_when_all_paths_agree(self):
        code = rows("mov r13, rdx", "je 0x4", "call 0x80", "jne 0x2",
                    "lea rcx, [r13 + 0x18]", "call 0x50")

        def source():
            return delegates._object_origin(Flow(code), (5, "rcx", 0), Value("unknown", 5, 24),
                                            [self.key], self.methods, None, set(), {}, {})[1]

        self.assertEqual(source()["parameter"], "Input")
        for op, arg in (("mov", "r13, rcx"), ("xor", "r13d, r13d"), ("add", "r13, 8"), ("jmp", "rax")):
            code[2] = (2, 1, op, arg)
            self.assertIsNone(source())
        code[2] = (2, 1, "call", "0x80")
        code[4] = (4, 1, "lea", "rcx, [rdx + 0x18]")
        self.assertIsNone(source())  # Volatile RDX is lost on the call path.

    def test_spill_is_lost_on_alias_store_call_or_stack_change(self):
        code = rows("mov qword ptr [rsp + 0x28], rdx", "test rdx, rdx", "mov rbx, qword ptr [rsp + 0x28]",
                    "lea rcx, [rbx + 0x48]", "call 0x60")
        def origin():
            flow = Flow(code)
            return flow.site_origin((4, "rcx", 0), flow.before(4, "rcx"))

        self.assertEqual(origin(), Value("input", 1, 72))
        for op, arg in (("call", "0x80"), ("mov", "byte ptr [rdi], 1"), ("sub", "rsp, 0x20")):
            code[1] = (1, 1, op, arg)
            self.assertIsNone(origin())

    def test_indirect_jump_requires_a_complete_tail_epilogue(self):
        code = rows("push rdi", "sub rsp, 0x20", "mov rdi, rcx", "mov rbx, qword ptr [rdi + 0x50]",
                    "lea rcx, [rbx + 0x18]", "call 0x40", "add rsp, 0x20", "pop rdi",
                    "jmp qword ptr [rax + 0x100]")
        mappings = SimpleNamespace(classes={"Panel": SimpleNamespace(parent=None)})

        def source(complete=True):
            flow = Flow(code, complete=complete)
            return delegates._object_origin(flow, (5, "rcx", 0), flow.before(5, "rcx"), [self.key],
                                            self.methods, mappings, set(), {("Panel", 80): ("Item", "Entry")}, {})[1]

        self.assertEqual(source()["field"], "Item")
        self.assertIsNone(source(complete=False))
        code[6] = (6, 1, "test", "rax, rax")
        self.assertIsNone(source())

    def test_inline_weak_source_needs_a_typed_field_on_the_enclosing_object(self):
        code = rows("lea rbx, [rcx + 0x88]", "mov rcx, rbx", "call 0x80", "mov r15, rax",
                    "je 0x6", "call 0x40", "lea r14, [r15 + 0x10]", "movsxd rbp, dword ptr [r14 + 0x10]")
        mappings = SimpleNamespace(classes={"Panel": SimpleNamespace(parent="Base"),
                                            "Base": SimpleNamespace(parent=None)})
        weak = {("Base", 136): ("Stored", "Inventory")}
        def trace(keys):
            return delegates._object_origin(Flow(code), (7, "r14", 8), Value("unknown", 7, 24),
                                            keys, self.methods, mappings, {"0x80"}, {}, weak)
        value, source, base = trace([self.key])
        self.assertEqual(value, Value("call", 2, 24))
        self.assertEqual(base, Value("input", 0, 136))
        self.assertEqual((source["fieldOwner"], source["field"], source["fieldKind"]),
                         ("Base", "Stored", "WeakObject"))
        self.assertIsNone(trace([self.key, ("Other", "Setup")])[1])
        weak.clear()
        self.assertIsNone(trace([self.key])[1])
        code[5] = (5, 1, "mov", "r15, rax")
        self.assertEqual(trace([self.key])[2], base)  # Another copy of the same lookup.
        code[5] = (5, 1, "mov", "r15, rdi")
        self.assertIsNone(trace([self.key])[2])

    def test_ambiguous_abi_does_not_supply_a_parameter_type(self):
        def source():
            return delegates._input_source([self.key], self.methods, 1)
        self.assertEqual(source()["parameterType"], "Inventory")
        for changes in (dict(returnType="Struct<Large>"), dict(signature="partial"),
                        dict(parameters=[dict(self.arg, reference=True)]), dict(static=True)):
            self.methods[self.key] = dict(self.method, **changes)
            self.assertIsNone(source())


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE reflection(report TEXT);
            INSERT INTO reflection VALUES ('{}');
            CREATE TABLE class_methods(owner TEXT,name TEXT,declaration TEXT);
            INSERT INTO class_methods VALUES ('First','Changed','{"native":true}');
            INSERT INTO class_methods VALUES ('Other','Changed','{"native":true}');
        """)
        self.report = dict(source="A")
        self.game = SimpleNamespace(reflection=None)
        self.args = SimpleNamespace(action="native", names=["Child", "Changed"], limit=20)

    def query(self, owner):
        return behavior.query(self.db, self.report, self.args, [dict(mapped=True, name=owner)])

    def test_immediate_receiver_call_disambiguates_same_name_and_name_only_stays_separate(self):
        sites = {"Changed": [dict(immediateCall=dict(owner="First"), event="Updated"),
                             dict(operation="remove", eventCandidate=dict(callbackOwner="First", event="Updated"),
                                  counterpartHint=dict(callbackOwner="First", event="Updated"))]}
        stats = dict(version=behavior.VERSION, status="indexed")
        with patch.object(behavior, "_inspect", return_value=(stats, {}, sites, {}, [])) as inspect:
            with self.assertRaisesRegex(ValueError, "changed"):
                behavior.ensure(self.db, self.report, self.game, None, lambda: "B")
            self.assertTrue(behavior.ensure(self.db, self.report, self.game, None, lambda: "A"))
            self.assertFalse(behavior.ensure(self.db, self.report, self.game, None, lambda: "A"))
            self.assertEqual(inspect.call_count, 2)
        self.assertEqual(self.query("First")["totalSites"], 2)
        other = self.query("Other")
        self.assertEqual([s["match"] for s in other["delegateSites"]], ["name-only"])
        self.assertNotIn("eventCandidate", other["delegateSites"][0])
        self.assertNotIn("counterpartHint", other["delegateSites"][0])
        self.assertEqual(other["activeSubscription"], "unknown")
        args = SimpleNamespace(action="native-sites", names=["updated"], event=True, limit=20)
        site, = behavior.query(self.db, self.report, args, [])["delegateSites"]
        self.assertEqual(site["callback"], "Changed")
        args.candidate_event = True
        args.event = False
        site, = behavior.query(self.db, self.report, args, [])["delegateSites"]
        self.assertEqual(site["eventCandidate"]["event"], "Updated")
        self.assertNotIn("event", site)

    def test_enclosing_method_does_not_identify_callback_receiver_or_event(self):
        with self.db:
            self.db.execute("""INSERT INTO class_methods VALUES ('Panel','SetSource',
                '{"owner":"Panel","name":"SetSource","native":true,"blueprintCallable":false,
                  "signature":"partial","parameters":[{"name":"Source","type":"?"}]}')""")
        entries = {("Panel", "SetSource"): dict(targetRva="0x10", scan="partial")}
        sites = {"Changed": [dict(functionRva="0x10", operation="remove"),
                             dict(functionRva="0x20", operation="addUnique")],
                 "Ready": [dict(functionRva="0x10", operation="addUnique")]}
        stats = dict(version=behavior.VERSION, status="indexed")
        with patch.object(behavior, "_inspect", return_value=(stats, entries, sites, {}, [])):
            behavior.ensure(self.db, self.report, self.game, None, lambda: "A")
        result = self.query("Other")
        self.assertEqual(result["functionContexts"]["0x20"], {"match": "unmatched"})
        context = result["functionContexts"]["0x10"]
        self.assertEqual(context["match"], "unique-target")
        self.assertFalse(context["declaration"]["blueprintCallable"])
        self.assertEqual(context["declaration"]["signature"], "partial")
        self.assertEqual(context["declaration"]["parameters"][0]["name"], "Source")
        self.assertEqual(result["delegateSites"][0]["match"], "name-only")
        self.assertNotIn("event", result["delegateSites"][0])
        self.assertIsNone(result["results"][0]["containedSites"])
        self.args.limit = 1
        self.assertEqual(list(self.query("Other")["functionContexts"]), ["0x10"])
        self.args.names = ["Panel", "SetSource"]
        result = self.query("Panel")
        self.assertEqual(result["delegateSites"], [])
        method, = result["results"]
        self.assertEqual(method["declaration"], context["declaration"])
        contained = method["containedSites"]
        self.assertEqual(contained["total"], 2)
        self.assertTrue(contained["truncated"])
        self.assertEqual([s["callback"] for s in contained["results"]], ["Changed"])

    def test_shared_dispatch_target_does_not_pick_an_owner_in_either_direction(self):
        entries = {(owner, "Changed"): dict(targetRva="0x10", scan="shared-target")
                   for owner in ("First", "Other")}
        sites = {"Changed": [dict(functionRva="0x10", event="Updated", operation="addUnique")]}
        stats = dict(version=behavior.VERSION, status="indexed")
        with patch.object(behavior, "_inspect", return_value=(stats, entries, sites, {}, [])):
            behavior.ensure(self.db, self.report, self.game, None, lambda: "A")
        args = SimpleNamespace(action="native-sites", names=["Updated"], event=True, limit=20)
        result = behavior.query(self.db, self.report, args, [])
        self.assertEqual(result["functionContexts"], {"0x10": {"match": "shared-target"}})
        self.assertIsNone(self.query("First")["results"][0]["containedSites"])

    def test_missing_decoder_is_not_a_zero_hit(self):
        with patch.object(behavior, "_inspect", side_effect=UnsupportedRegistration("missing decoder")):
            behavior.ensure(self.db, self.report, self.game, None, lambda: "A")
        with self.assertRaisesRegex(ValueError, "missing decoder"):
            self.query("First")
