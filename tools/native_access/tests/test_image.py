from types import SimpleNamespace
import unittest

from .. import image as executable


class ImageTests(unittest.TestCase):
    def test_names_use_string_start_and_do_not_duplicate_substring_hits(self):
        image = SimpleNamespace(ro=SimpleNamespace(base=100, data=b"OneThing\0\0" + "Thing".encode("utf-16-le")),
                                rw=SimpleNamespace(base=200, data=b""))
        names = list(executable.names(image, ["thing", "One"]))
        self.assertEqual([(n.address, n.text) for n in names], [(100, "OneThing"), (110, "Thing")])
        self.assertEqual(list(executable.names(image, ["Absent"])), [])
