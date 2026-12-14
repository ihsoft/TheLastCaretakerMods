#include "VoyagePrimaryAsset.h"

namespace VoyagePrimary
{
    struct FNativeDefault
    {
        FName Type;
        FName NameOverride;
    };

    struct FScan
    {
        FName Base;
        TArray<FString> Directories;
        TArray<FString> Assets;
    };

    #include "VoyagePrimaryProfile.inl"

    static bool Under(const FString& Package, const TArray<FString>& Directories)
    {
        return Directories.ContainsByPredicate([&Package](const FString& Directory)
        {
            return Package.StartsWith(Directory + TEXT("/"));
        });
    }
}

UVoyageBaseDataAsset::UVoyageBaseDataAsset()
{
    // Native defaults belong to the most specific class. Asset overrides load
    // afterwards, including Material and Part on subclasses defaulting to Item.
    for (const UClass* Class = GetClass(); Class; Class = Class->GetSuperClass())
    {
        if (const auto* Default = VoyagePrimary::NativeDefaults.Find(Class->GetFName()))
        {
            Type = FPrimaryAssetType(Default->Type);
            PrimaryAssetNameOverride = Default->NameOverride;
            break;
        }
    }
}

FPrimaryAssetId UVoyageBaseDataAsset::GetPrimaryAssetId() const
{
    // Overlapping scans are common. A directory alone never determines Type.
    const auto* Scan = VoyagePrimary::Scans.Find(Type.GetName());
    if (!Scan || !IsAsset())
    {
        return {};
    }
    const FString Package = GetOutermost()->GetName();
    if (VoyagePrimary::Under(Package, VoyagePrimary::Excluded) ||
        !(VoyagePrimary::Under(Package, Scan->Directories) || Scan->Assets.Contains(GetPathName())))
    {
        return {};
    }
    for (const UClass* Class = GetClass(); Class; Class = Class->GetSuperClass())
    {
        if (Class->GetFName() == Scan->Base)
        {
            return FPrimaryAssetId(Type, PrimaryAssetNameOverride.IsNone() ? GetFName() : PrimaryAssetNameOverride);
        }
    }
    return {};
}
