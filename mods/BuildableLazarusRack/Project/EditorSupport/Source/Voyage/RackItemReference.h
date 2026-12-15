#pragma once
// Tagged editor mirrors for the two rack DataAssets. See source-provenance.md.
#include "VoyagePrimaryAsset.h"
#include "Engine/Texture2D.h"
#include "RackItemReference.generated.h"

UENUM()
enum class EVoyageItemCategory : uint8 { Undefined = 0, Module = 18 };
UENUM()
enum class EVoyageItemQuality : uint8 { Poor = 0, Artifact = 4 };
UENUM()
enum class EVoyageSkillUnlockMethod : uint8 { Unknown, Level, Tier, Never };

USTRUCT()
struct FVoyageSkillUnlock
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, Category="Skill") EVoyageSkillUnlockMethod UnlockMethod{};
    UPROPERTY(EditAnywhere, Category="Skill") int32 Cost = 0;
    UPROPERTY(EditAnywhere, Category="Skill") int32 Requirement = 0;
};

USTRUCT()
struct FVoyageItemDropVariation
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, Category="Item") TSoftObjectPtr<UObject> RenderAsset;
    UPROPERTY(EditAnywhere, Category="Item") TSoftObjectPtr<UObject> PhysicalMaterialOverride;
    UPROPERTY(EditAnywhere, Category="Item") TMap<FName, TSoftObjectPtr<UObject>> MaterialOverridesBySlotName;
    UPROPERTY(EditAnywhere, Category="Item") TMap<int32, TSoftObjectPtr<UObject>> MaterialOverridesBySlotIndex;
};

USTRUCT()
struct FVoyageDestructibleObjectProperties
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, Category="Item") float Health = 0;
    UPROPERTY(EditAnywhere, Category="Item") float DestructionDamageThreshold = 0;
};

UCLASS(BlueprintType, Blueprintable, EditInlineNew)
class VOYAGE_API UVoyageCraftingLocationGenerator : public UObject { GENERATED_BODY() };
UCLASS()
class VOYAGE_API UVoyageItemCategoryAsset : public UVoyageBaseDataAsset { GENERATED_BODY() };
UCLASS(BlueprintType)
class VOYAGE_API UVoyageItemBase : public UVoyageBaseDataAsset
{ GENERATED_BODY() };
UCLASS(BlueprintType)
class VOYAGE_API UVoyageItem : public UVoyageItemBase
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Item") TObjectPtr<UTexture2D> Icon;
    UPROPERTY(EditAnywhere, Category="Item") EVoyageItemCategory Category{};
    UPROPERTY(EditAnywhere, Category="Item") TObjectPtr<UVoyageItemCategoryAsset> CategoryAsset;
    UPROPERTY(EditAnywhere, Category="Item") EVoyageItemQuality Quality{};
    UPROPERTY(EditAnywhere, Category="Item") bool bIsDismantlable = false;
    // The explicit false in the game item must survive delta serialization.
    UPROPERTY(EditAnywhere, Category="Item") bool bIsRecyclable = true;
    UPROPERTY(EditAnywhere, Category="Item") bool bIsRepairable = false;
    UPROPERTY(EditAnywhere, Category="Item") float Weight = 0;
    UPROPERTY(EditAnywhere, Category="Item") FName Tag;
    UPROPERTY(EditAnywhere, Category="Crafting") float CraftTime = 0;
    UPROPERTY(EditAnywhere, Category="Crafting") uint8 CraftFilter = 0;
    UPROPERTY(EditAnywhere, Instanced, Category="Crafting") TObjectPtr<UVoyageCraftingLocationGenerator> CraftingLocationGenerator;
    UPROPERTY(EditAnywhere, Category="Crafting") TMap<TObjectPtr<UVoyageItem>, int32> Components;
    UPROPERTY(EditAnywhere, Category="Crafting") float DismantleDuration = 0;
    UPROPERTY(EditAnywhere, Category="Crafting") float DismantleElectricityCost = 0;
    UPROPERTY(EditAnywhere, Category="Crafting") TMap<TObjectPtr<UVoyageItem>, int32> RepairComponents;
    UPROPERTY(EditAnywhere, Category="Crafting") float RepairDuration = 0;
    UPROPERTY(EditAnywhere, Category="Crafting") float RepairElectricityCost = 0;
    UPROPERTY(EditAnywhere, Category="Placement") TArray<FVoyageItemDropVariation> DropVariations;
    UPROPERTY(EditAnywhere, Category="Placement") TSoftClassPtr<AActor> DroppedActor;
    UPROPERTY(EditAnywhere, Category="Item") FVoyageDestructibleObjectProperties DestructibleObjectProperties;
};

UCLASS()
class VOYAGE_API UVoyageItemPart : public UVoyageItem { GENERATED_BODY() };

UCLASS(BlueprintType)
class VOYAGE_API UVoyageSkill : public UVoyageBaseDataAsset
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Skill") FVoyageSkillUnlock Unlock;
    UPROPERTY(EditAnywhere, Category="Skill") TArray<TObjectPtr<UVoyageItem>> Items;
    UPROPERTY(EditAnywhere, Category="Skill") TObjectPtr<UTexture2D> Icon;
};
