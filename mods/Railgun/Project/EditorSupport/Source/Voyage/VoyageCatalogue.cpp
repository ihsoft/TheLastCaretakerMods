#include "VoyageItem.h"
#include "VoyageSkill.h"
#include "UObject/AssetRegistryTagsContext.h"

namespace
{
void AddTag(FAssetRegistryTagsContext Context, FName Name, FString Value)
{
    Context.AddTag(UObject::FAssetRegistryTag(Name, MoveTemp(Value), UObject::FAssetRegistryTag::TT_Hidden));
}

void AddAvailability(FAssetRegistryTagsContext Context)
{
    AddTag(Context, TEXT("bExcludeFromDemo"), TEXT("False"));
    AddTag(Context, TEXT("bExcludeFromDistribution"), TEXT("False"));
    AddTag(Context, TEXT("VersionRange"),
        TEXT("(InitialVersion=(MajorVersion=0,MinorVersion=0,PatchVersion=0),bHasSunsetVersion=False,")
        TEXT("SunsetVersion=(MajorVersion=99999,MinorVersion=0,PatchVersion=0))"));
}
}

void UVoyageSkill::GetAssetRegistryTags(FAssetRegistryTagsContext Context) const
{
    Super::GetAssetRegistryTags(Context);
    AddAvailability(Context);
}

void UVoyageItem::GetAssetRegistryTags(FAssetRegistryTagsContext Context) const
{
    Super::GetAssetRegistryTags(Context);
    if (!GetPrimaryAssetId().IsValid()) return;
    AddAvailability(Context);

    // Voyage exposes both reflected and display names for these item flags.
    auto AddFlag = [&](const TCHAR* Key, bool Value)
    {
        const TCHAR* Text = Value ? TEXT("True") : TEXT("False");
        AddTag(Context, Key, Text);
        AddTag(Context, Key + 1, Text);
    };
    AddTag(Context, TEXT("bAllowFabricationOnTop"), TEXT("False"));
    AddFlag(TEXT("bCanGainLootExp"), true);
    AddFlag(TEXT("bIsRecyclable"), true);
    AddFlag(TEXT("bIsDestructible"), bIsDestructible);
    AddFlag(TEXT("bIsDismantlable"), bIsDismantlable);
    AddFlag(TEXT("bIsRepairable"), bIsRepairable);
    AddTag(Context, TEXT("Category"), UEnum::GetValueAsString(Category));
    AddTag(Context, TEXT("Quality"), UEnum::GetValueAsString(Quality));
    AddTag(Context, TEXT("Weight"), FString::Printf(TEXT("%.9g"), double(Weight)));
    AddTag(Context, TEXT("CraftFilter"), FString::FromInt(CraftFilter));
    AddTag(Context, TEXT("Tag"), Tag.ToString());
}
