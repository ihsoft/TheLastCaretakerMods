// EDITOR-ONLY IDENTITY MIRROR for Steam build 25880952 (UE 5.8).
// Runtime implementation is supplied by Voyage; never ship this module.

#pragma once

#include "Components/ActorComponent.h"
#include "VoyageModuleComponent.generated.h"

class UModuleSocketComponent;

UCLASS(BlueprintType, ClassGroup = (Voyage), meta = (BlueprintSpawnableComponent))
class VOYAGE_API UVoyageModuleComponent : public UActorComponent
{
    GENERATED_BODY()

public:
    UPROPERTY(BlueprintReadOnly, Category = "Voyage")
    TArray<TObjectPtr<UModuleSocketComponent>> Sockets;

    UFUNCTION(BlueprintPure, Category = "Voyage")
    static UVoyageModuleComponent* GetMasterModuleFromActor(AActor* Actor)
    {
        return nullptr;
    }

    UFUNCTION(BlueprintPure, Category = "Voyage")
    int32 GetSecondaryGroupId(FName Key) const
    {
        return 0;
    }

    UFUNCTION(BlueprintCallable, Category = "Voyage")
    void UpdateSecondaryGroup(FName GroupName, int32 GroupId) {}

    UFUNCTION(BlueprintCallable, Category = "Voyage")
    void RemoveSecondaryGroup(FName Key) {}

    UFUNCTION(BlueprintCallable, Category = "Voyage")
    void AddExternalSocket(UModuleSocketComponent* Socket) {}

    UFUNCTION(BlueprintCallable, Category = "Voyage")
    void RemoveExternalSocket(UModuleSocketComponent* Socket) {}
};
