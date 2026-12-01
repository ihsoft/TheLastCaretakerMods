#pragma once
// Station holster configuration and active equipment lookup. Steam26971318 / UE5.8.
// Only authored slot configuration and proved Blueprint APIs are exposed.
#include "VoyageBaseBarComponent.h"
#include "VoyageEquipmentActor.h"
#include "VoyageWeaponHolsterTypes.h"
#include "VoyageWeaponHolsterComponent.generated.h"

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageHolsterSlotConfig
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="VoyageHolsterSlotConfig")
    EVoyageHolsterSlotType Type = EVoyageHolsterSlotType::Any;
};

UCLASS(meta=(BlueprintSpawnableComponent))
class VOYAGE_API UVoyageWeaponHolsterComponent : public UVoyageBaseBarComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="VoyageWeaponHolsterComponent")
    TArray<FVoyageHolsterSlotConfig> HolsterSlots;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="VoyageWeaponHolsterComponent") FName SkeletonSocketTag;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="VoyageWeaponHolsterComponent") FName EquipmentComponentTag;

    UFUNCTION(BlueprintPure, Category="Voyage Mirror")
    AVoyageEquipmentActor* GetActiveSlotActor(bool bDucked) const
    {
        return nullptr;
    }
};
