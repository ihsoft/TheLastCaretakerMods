using CUE4Parse.UE4.Assets.Exports.Material;
using CUE4Parse_Conversion.Options;

namespace VoyageExporter;

internal static class MaterialInputs
{
    internal static readonly ExportOptions Png = new(textureFormat: ETextureFormat.Png, exportHdrTexturesAsHdr: false);

    internal static List<UUnrealMaterial> ParentChain(UMaterialInterface material)
    {
        var chain = new List<UUnrealMaterial>();
        for (UUnrealMaterial? current = material; current != null;
             current = (current as UMaterialInstance)?.Parent?.Load<UUnrealMaterial>())
        {
            if (chain.Count >= 64 || chain.Any(x => x.GetPathName() == current.GetPathName()))
                throw new InvalidDataException($"Cyclic/too-deep material parent chain: {material.GetPathName()}");
            chain.Add(current);
        }
        return chain;
    }

    internal static IEnumerable<(string Name, UUnrealMaterial Texture)> Textures(CMaterialParams2 parameters, string asset)
    {
        foreach (var pair in parameters.Textures.OrderBy(x => x.Key, StringComparer.Ordinal))
        {
            var texture = pair.Value.Load<UUnrealMaterial>()
                ?? throw new InvalidDataException($"Unresolved texture parameter {pair.Key} on {asset}");
            yield return (pair.Key, texture);
        }
    }
}
