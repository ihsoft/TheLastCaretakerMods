#pragma once

#include "Engine/DataAsset.h"
#include "Engine/Texture2D.h"
#include "MacroContracts.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageItem : public UPrimaryDataAsset
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Item") FText Name;
    UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Item") TObjectPtr<UTexture2D> Icon;
};

UENUM(BlueprintType)
enum class EVoyageMacroArchetype : uint8 { Craft, Build, Inventory, Sequence };

UCLASS(Abstract, BlueprintType)
class VOYAGE_API UVoyageMacroAction : public UObject
{
    GENERATED_BODY()
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageItemMacro : public UVoyageItem
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Macro") EVoyageMacroArchetype Archetype = EVoyageMacroArchetype::Craft;
    UPROPERTY(EditAnywhere, Category="Macro", meta=(AllowAbstract="true")) TSubclassOf<UVoyageMacroAction> ActionClass;
    virtual FPrimaryAssetId GetPrimaryAssetId() const override { return FPrimaryAssetId(TEXT("Macro"), GetFName()); }
};
