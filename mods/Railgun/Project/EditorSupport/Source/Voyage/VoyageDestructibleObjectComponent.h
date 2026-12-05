// SHELL-ONLY mirror revalidated for Steam25191271 / UE5.8 parser target.
// Method: public mappings + stock CDO/default-subobject JSON; see
// ../../../../ARCHITECTURE.md for prefix limits and Steam build change gate.
// EDITOR-ONLY IDENTITY MIRROR for Steam build 23962331.
// Runtime implementation is supplied by Voyage; never ship this module.

#pragma once

#include "Components/ActorComponent.h"
#include "VoyageDestructibleObjectComponent.generated.h"

// Steam 27024100 reflected delegate. Change is the signed health delta.
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyageDestructibleInterfaceHealthChangedDelegate,
    UObject*, Target, float, Change);

UCLASS(BlueprintType, ClassGroup = (Voyage), meta = (BlueprintSpawnableComponent))
class VOYAGE_API UVoyageDestructibleObjectComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintAssignable, Category="Damage")
    FVoyageDestructibleInterfaceHealthChangedDelegate OnHealthChanged;
};
