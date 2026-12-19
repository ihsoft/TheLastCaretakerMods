"""Voyage material recipes applied to SharpGLTF builders before serialization."""

from io import BytesIO
import struct

GUIDE = "/Game/AssetSets/Common/DecalSet_Props_A/Materials/MI_RecyclerGuides.MI_RecyclerGuides"
GUIDE_STRENGTH = 9.0  # Lit preview setting, not a measured Unreal intensity.


def masked_color(base, mask, layers):
    """Apply linear RGB multipliers to sRGB albedo in strips, retaining the original alpha."""
    import numpy as np

    if mask.size != base.size:
        raise ValueError(f"ColorMask size {mask.size} differs from base color {base.size}")
    out = np.array(base.convert("RGBA"))
    for y in range(0, base.height, 128):
        strip = out[y:y + 128, :, :3]
        rgb = strip.astype(np.float32) / 255
        weights = np.asarray(mask.crop((0, y, base.width, y + len(strip))).convert("RGB"), dtype=np.float32) / 255
        linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
        for channel, color in layers:
            linear *= 1 + weights[:, :, channel:channel + 1] * (np.asarray(color, dtype=np.float32) - 1)
        linear = linear.clip(0, 1)
        strip[:] = np.rint(255 * np.where(linear <= .0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - .055))
    return out


def _rgb(color):
    return color.R, color.G, color.B


def _pixels(image):
    from PIL import Image

    with Image.open(BytesIO(memoryview(image.Content.Content.ToArray()))) as source:
        return source.convert("RGBA")


def _encode(pixels, name):
    from PIL import Image
    from SharpGLTF.Materials import ImageBuilder
    from System import Array, Byte

    stream = BytesIO()
    Image.fromarray(pixels).save(stream, format="PNG", compress_level=2)
    payload = Array.CreateInstance(Byte, stream.tell())
    memoryview(payload).cast("B")[:] = stream.getbuffer()
    updated = ImageBuilder.op_Implicit(payload)
    updated.Name = name
    return updated


def _image(material, channel):
    binding = material.GetChannel(channel)
    return binding.Texture.PrimaryImage if binding and binding.Texture else None


def _mask(texture, options):
    from PIL import Image
    from CUE4Parse_Conversion.Textures import TextureDecoder, TextureEncoder

    decoded = TextureDecoder.Decode(texture, options)
    data, _ = TextureEncoder.Encode(decoded, options, None)
    with Image.open(BytesIO(memoryview(data))) as image:
        return image.convert("RGB")


def _to_srgb(pixels):
    import numpy as np

    x = np.arange(256, dtype=np.float32) / 255
    table = np.rint(255 * np.where(x <= .0031308, 12.92 * x, 1.055 * x ** (1 / 2.4) - .055)).astype('uint8')
    pixels[:, :, :3] = table[pixels[:, :, :3]]


def _stacked(obj):
    target = "/Game/AssetSets/Items/Materials/Stacks/Materials/Parent/M_StackedMaterial_Opaque.M_StackedMaterial_Opaque"
    seen = set()
    while obj:
        path = str(obj.GetPathName())
        if path in seen or len(seen) >= 64:
            raise ValueError(f"Invalid material parent chain at {path}")
        if path == target:
            return True
        seen.add(path)
        ref = getattr(obj, "Parent", None)
        obj = ref.Load() if ref and not ref.IsNull else None
    return False


def _micro_maps(material, params, record, options):
    import numpy as np
    from SharpGLTF.Materials import KnownChannel as Channel
    from System.Numerics import Vector4

    def key(item):
        return "".join(x for x in str(item.Key).lower() if x.isalnum())

    scalars = {key(x): x.Value for x in params.Scalars}
    switches = {key(x): x.Value for x in params.Switches}
    tiling = float(np.clip(scalars.get("microtiling", 1), .125, 64))
    low, high = sorted(np.clip([scalars.get("roughnessmin", .2), scalars.get("roughnessmax", .7)], 0, 1))
    colors = [_rgb(x.Value) for x in params.Colors if key(x) in ("basecolor", "basecolour", "colortint", "tint")]
    if len(colors) == 1 and switches.get("usecolortint", True) and switches.get("usetint", True):
        material.WithBaseColor(Vector4(*map(float, np.clip(colors[0], 0, 1)), 1))
    if not _image(material, Channel.MetallicRoughness) and params.Textures.ContainsKey("MicroORM"):
        texture = params.Textures["MicroORM"].Load()
        orm = _encode(np.asarray(_mask(texture, options)), str(texture.Name))
        material.WithMetallicRoughness(orm)
        material.WithOcclusion(orm)
        material.WithMetallicRoughness(float(np.clip(scalars.get("metallic", 1), 0, 1)), 1.)
        record["microORM"] = str(texture.GetPathName())

    def indices(size):
        return np.minimum(((np.arange(size, dtype=np.float32) / size * tiling % 1) * size).astype(int), size - 1)

    for channel in (Channel.BaseColor, Channel.Normal, Channel.MetallicRoughness):
        original = _image(material, channel)
        if not original:
            continue
        source = _pixels(original)
        out = np.asarray(source)[np.ix_(indices(source.height), indices(source.width))]
        if channel == Channel.BaseColor:
            for y in range(0, source.height, 128):
                strip = out[y:y + 128, :, :3]
                rgb = strip.astype(np.float32) / 255
                linear = np.where(rgb <= .04045, rgb / 12.92, ((rgb + .055) / 1.055) ** 2.4)
                lum = linear @ np.array([.2126, .7152, .0722], dtype=np.float32)
                strip[:] = np.rint(255 * np.where(lum <= .0031308, 12.92 * lum, 1.055 * lum ** (1 / 2.4) - .055))[:, :, None]
        elif channel == Channel.MetallicRoughness:
            rough = (low + (high - low) * (out[:, :, 1] / 255) if switches.get("usemicroroughness", True)
                     else scalars.get("mainroughness", .3))
            out[:, :, 1] = np.rint(255 * np.clip(rough, 0, 1))
        updated = _encode(out, f"{material.Name}-{channel}")
        if channel == Channel.MetallicRoughness and _image(material, Channel.Occlusion) == original:
            material.WithChannelImage(Channel.Occlusion, updated)
        material.WithChannelImage(channel, updated)
    record.update(recipe="StackedOpaque", tiling=tiling)


def _atlas(material, lod, path):
    from SharpGLTF.Materials import KnownChannel

    def size(image):
        # Conversion embeds PNGs. Only read IHDR, including for very large Nanite atlases.
        header = bytes(image.Content.Content.Slice(0, 24).ToArray())
        return struct.unpack_from(">II", header, 16) if header.startswith(b"\x89PNG\r\n\x1a\n") else (0, 0)

    base = _image(material, KnownChannel.BaseColor)
    if not base:
        return 1
    width, height = size(base)
    if not height or width <= height or width % height or any(
            size(c.Texture.PrimaryImage) != (width, height) for c in material.Channels
            if c.Texture and c.Texture.PrimaryImage and c.Texture.PrimaryImage != base):
        return 1
    indices = set()
    for section in lod.Sections:
        slot = lod.Owner.GetMaterial(section)
        if slot and slot.Material and not slot.Material.IsNull and str(slot.Material.Load().GetPathName()) == path:
            start = section.FirstIndex
            indices.update(memoryview(lod.Indices).cast('B').cast('I')[start:start + 3 * section.NumFaces])
    if not indices:
        return 1
    vertices = lod.Vertices
    u = [vertices[i].Uv.U for i in indices]
    return width // height if -.1 <= min(u) < .1 and 1.1 < max(u) <= width // height + .1 else 1


class PreviewMaterials:
    def __init__(self, options, exporter, mode):
        from SharpGLTF.Materials import MaterialBuilder
        from System.Collections.Generic import HashSet, ReferenceEqualityComparer

        self.exporter = exporter
        self.options = options
        self.mode = mode
        self.report = []
        self.processed = HashSet[MaterialBuilder](ReferenceEqualityComparer.Instance)
        self.panels = {}
        self.atlases = {}

    def apply_mesh(self, mesh, lod):
        from System.Numerics import Vector2

        for material in mesh.Materials:
            obj = self.exporter.GetSource(material)
            if obj:
                path = str(obj.GetPathName())
                columns = _atlas(material, lod, path)
                if self.atlases.setdefault(path, columns) != columns:
                    raise ValueError(f"Conflicting atlas UV ranges for {path}")
                if columns > 1:
                    for channel in material.Channels:
                        if channel.Texture:
                            channel.Texture.WithTransform(Vector2.Zero, Vector2(1 / columns, 1), 0, None)
            self.apply(material)

    def apply(self, material):
        import numpy as np
        from SharpGLTF.Materials import AlphaMode, KnownChannel
        from System.Numerics import Vector3, Vector4

        if not self.processed.Add(material):
            return
        obj = self.exporter.GetSource(material)
        record = dict(name=str(material.Name), recipe="Conversion")
        self.report.append(record)
        if not obj:
            record["omission"] = "Unresolved material or fallback"
            return
        path = str(obj.GetPathName())
        record.update(path=path, atlasColumns=self.atlases.get(path, 1))
        cache = self.exporter.Cache
        params = cache.ReadParameters(obj, self.options.MaterialDepth)
        pbr = cache.ResolveMaterial(obj, self.options.MaterialDepth)
        for channel, texture in ((KnownChannel.BaseColor, pbr.BaseColorTexture),
                                 (KnownChannel.Emissive, pbr.EmissiveTexture)):
            if texture and not texture.SRGB:
                image = _image(material, channel)
                if image:
                    pixels = np.array(_pixels(image))
                    _to_srgb(pixels)
                    material.WithChannelImage(channel, _encode(pixels, f"{material.Name}-{channel}-srgb"))
                    record.setdefault("linearToSrgb", []).append(str(channel))
        if self.mode == "PbrApproximation":
            return
        if path == GUIDE:
            if material.AlphaMode != AlphaMode.MASK or not params.Colors.ContainsKey("Tint"):
                raise ValueError(f"Expected a masked guide with Tint at {path}")
            tint = _rgb(params.Colors["Tint"])
            if max(tint) <= 0:
                raise ValueError(f"Empty guide tint at {path}")
            material.WithBaseColor(Vector4(*tint, 1))
            material.WithEmissive(Vector3(*(v / max(tint) for v in tint)), GUIDE_STRENGTH)
            record.update(recipe="lit guide", tint=tint, strength=GUIDE_STRENGTH)
        elif _stacked(obj):
            _micro_maps(material, params, record, self.options)
        elif params.Textures.ContainsKey("ColorMask"):
            layers = []
            for index, color in enumerate(("Red", "Green", "Blue")):
                switch = color + " Mask"
                if params.Switches.ContainsKey(switch) and params.Switches[switch]:
                    layers.append((index, _rgb(params.Colors["MaskedColor " + color])))
            if layers:
                if path not in self.panels:
                    base = _image(material, KnownChannel.BaseColor)
                    texture = params.Textures["ColorMask"].Load()
                    if not base or not texture:
                        record["omission"] = "Unavailable base color or ColorMask"
                        return
                    pixels = masked_color(_pixels(base), _mask(texture, self.options), layers)
                    self.panels[path] = _encode(pixels, str(material.Name) + "-masked")
                    record.update(mask=str(texture.GetPathName()), layers=layers)
                material.WithChannelImage(KnownChannel.BaseColor, self.panels[path])
                record.update(recipe="ColorMask")
