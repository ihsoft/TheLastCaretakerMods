"""Voyage material recipes applied to SharpGLTF builders before serialization."""

from io import BytesIO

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


def _panels(material, params, options, layers):
    from PIL import Image
    from CUE4Parse_Conversion.Textures import TextureDecoder, TextureEncoder
    from SharpGLTF.Materials import ImageBuilder, KnownChannel
    from System import Array, Byte

    channel = material.GetChannel(KnownChannel.BaseColor)
    if not channel or not channel.Texture or not channel.Texture.PrimaryImage:
        raise ValueError(f"Missing base color for {material.Name}")
    base = channel.Texture.PrimaryImage.Content.Content.ToArray()
    texture = params.Textures["ColorMask"].Load()
    decoded = TextureDecoder.Decode(texture, options)
    data, _ = TextureEncoder.Encode(decoded, options, None)
    with Image.open(BytesIO(bytes(base))) as image, Image.open(BytesIO(bytes(data))) as mask:
        pixels = masked_color(image, mask, layers)
    stream = BytesIO()
    Image.fromarray(pixels).save(stream, format="PNG", compress_level=2)
    payload = Array.CreateInstance(Byte, stream.tell())
    memoryview(payload).cast("B")[:] = stream.getbuffer()
    updated = ImageBuilder.op_Implicit(payload)
    updated.Name = str(material.Name) + "-masked"
    return str(texture.GetPathName()), updated


class PreviewMaterials:
    def __init__(self, options):
        from CUE4Parse_Conversion import ExportSessionCache
        from SharpGLTF.Materials import MaterialBuilder
        from System.Collections.Generic import HashSet, ReferenceEqualityComparer

        self.cache = ExportSessionCache()
        self.options = options
        self.report = []
        self.processed = HashSet[MaterialBuilder](ReferenceEqualityComparer.Instance)
        self.panels = {}

    def apply(self, mesh, slots):
        from SharpGLTF.Materials import AlphaMode, KnownChannel
        from System.Numerics import Vector3, Vector4

        sources = {}
        for slot in slots:
            if slot.Material and not slot.Material.IsNull:
                obj = slot.Material.Load()
                sources.setdefault(str(slot.Name), {})[str(obj.GetPathName())] = obj
        for material in mesh.Materials:
            if not self.processed.Add(material):
                continue
            candidates = sources.get(str(material.Name), {})
            record = dict(name=str(material.Name), paths=list(candidates), recipe="Conversion")
            self.report.append(record)
            if len(candidates) != 1:
                record["omission"] = "Missing or ambiguous material binding"
                continue
            (path, obj), = candidates.items()
            # Separate components can load distinct builders for the same Unreal material.
            if path in self.panels:
                material.WithChannelImage(KnownChannel.BaseColor, self.panels[path])
                record.update(recipe="ColorMask", reused=True)
                continue
            params = self.cache.ReadParameters(obj, self.options.MaterialDepth)
            if path == GUIDE:
                if material.AlphaMode != AlphaMode.MASK or not params.Colors.ContainsKey("Tint"):
                    raise ValueError(f"Expected a masked guide with Tint at {path}")
                tint = _rgb(params.Colors["Tint"])
                if max(tint) <= 0:
                    raise ValueError(f"Empty guide tint at {path}")
                material.WithBaseColor(Vector4(*tint, 1))
                material.WithEmissive(Vector3(*(v / max(tint) for v in tint)), GUIDE_STRENGTH)
                record.update(recipe="lit guide", tint=tint, strength=GUIDE_STRENGTH)
            elif params.Textures.ContainsKey("ColorMask"):
                layers = []
                for index, color in enumerate(("Red", "Green", "Blue")):
                    switch = color + " Mask"
                    if params.Switches.ContainsKey(switch) and params.Switches[switch]:
                        layers.append((index, _rgb(params.Colors["MaskedColor " + color])))
                if layers:
                    mask, image = _panels(material, params, self.options, layers)
                    self.panels[path] = image
                    material.WithChannelImage(KnownChannel.BaseColor, image)
                    record.update(recipe="ColorMask", mask=mask, layers=layers)
