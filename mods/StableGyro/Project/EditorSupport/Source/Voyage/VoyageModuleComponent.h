// HAND-RECONSTRUCTED GAME API IDENTITY MIRROR: Steam build 25982825,
// UE 5.8.2 parser target. Used only to type the stock Gyro's custom module
// component in generated editor graphs. Revalidate on Steam build ID change.
// Editor-only; never ship this native mirror or author component defaults.

#pragma once

#include "Components/ActorComponent.h"
#include "VoyageItemResourceType.h"
#include "VoyageModuleComponent.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageModuleComponent : public UActorComponent
{
    GENERATED_BODY()

public:
    // Stock getter, Steam 25982825, verified native thunk 0x14532e790.
    UFUNCTION(BlueprintPure, Category="Resources")
    double GetResourceAmount(EModuleResourceType Type) const { return 0.0; }
};
