// Editor-only Voyage API mirror. Steam 25982825, UE 5.8.2.
// Signatures from the Shipping UFunction descriptors starting at 0x14b3e3bb8.
// Revalidate against reflection on game updates. No implementation ships.
#pragma once

#include "CoreMinimal.h"
#include "Subsystems/WorldSubsystem.h"
#include "StableGyroTemperatureContracts.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageTemperatureSubsystem : public UTickableWorldSubsystem
{
    GENERATED_BODY()

public:
    UFUNCTION(BlueprintCallable, Category="Temperature")
    int32 AddHeatSource(const FVector& Location, float DegreesPerSecond, float Radius, float RadiantDegrees) { return 0; }

    UFUNCTION(BlueprintCallable, Category="Temperature")
    void SetHeatSourceLocation(int32 SourceId, const FVector& Location) {}

    UFUNCTION(BlueprintCallable, Category="Temperature")
    void SetHeatSourcePower(int32 SourceId, float DegreesPerSecond) {}

    UFUNCTION(BlueprintCallable, Category="Temperature")
    void SetHeatSourceRadiance(int32 SourceId, float RadiantDegrees) {}

    UFUNCTION(BlueprintCallable, Category="Temperature")
    void RemoveHeatSource(int32 SourceId) {}
};
