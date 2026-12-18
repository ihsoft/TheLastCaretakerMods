"""Keep GLB bindings intact when shrinking a model for interactive preview."""
import json
import struct
import unittest
from unittest.mock import patch

from ..model_preview import _compact


class PreviewTests(unittest.TestCase):
    def test_unused_lod_and_source_images_can_precede_shared_geometry_and_maps(self):
        # Geometry accessors 1 and 2 share an interleaved view. The ORM texture
        # is shared by two material inputs, and there is an unused leading image.
        doc = dict(
            extras={"source": "omitted"},
            bufferViews=[dict(byteOffset=offset, byteLength=4) for offset in range(0, 16, 4)],
            accessors=[dict(bufferView=i) for i in (0, 2, 2)],
            meshes=[dict(primitives=[dict(attributes=dict(POSITION=1, NORMAL=2), material=0)])],
            images=[dict(bufferView=i) for i in (1, 3)],
            textures=[dict(source=1), dict(source=1)],
            materials=[dict(occlusionTexture=dict(index=1),
                            pbrMetallicRoughness=dict(metallicRoughnessTexture=dict(index=0)))])
        with patch("tools.voyage_tools.model_preview._preview_image", return_value=(b"rgb", True)) as resize:
            data, images, resized = _compact(doc, b"lod0skipmeshdata")
        resize.assert_called_once()
        self.assertEqual((images, resized), (1, 1))
        size, = struct.unpack_from("<I", data, 12)
        model = json.loads(data[20:20 + size])
        self.assertNotIn("extras", model)
        self.assertEqual(data[28 + size:], b"meshrgb\0")
        self.assertEqual(model["meshes"][0]["primitives"][0]["attributes"], dict(POSITION=0, NORMAL=1))
        self.assertEqual([a["bufferView"] for a in model["accessors"]], [0, 0])
        self.assertEqual([t["source"] for t in model["textures"]], [0, 0])
        self.assertEqual(model["images"], [dict(bufferView=1)])
