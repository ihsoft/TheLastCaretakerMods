#pragma once
// SHELL-ONLY mirror: Steam25827816 / UE5.8.
// Current native metadata and retained authored defaults. The generated Blueprint
// serializes only the named tagged fields; no mirror binary is shipped.

#include "VoyageBaseInventoryComponent.h"
#include "VoyageInventoryWeightLimitedComponent.generated.h"

UCLASS(meta=(BlueprintSpawnableComponent))
class VOYAGE_API UVoyageInventoryWeightLimitedComponent : public UVoyageBaseInventoryComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="VoyageInventoryWeightLimitedComponent") float MaxWeightLimit = 0.0f;
    // Sentinel default forces the authored false value into tagged output.
    UPROPERTY() bool bAllowBeyondWeightLimit = true;

    UFUNCTION(BlueprintCallable, Category="RailgunInventory")
    void SetMaxWeightLimit(float NewDefaultMax) {}

    // Steam 27024100 BP_Container_Base compares this with the incoming item's weight.
    UFUNCTION(BlueprintPure, Category="RailgunInventory")
    float GetRemainingWeightSpace() const { return 0.0f; }
};
