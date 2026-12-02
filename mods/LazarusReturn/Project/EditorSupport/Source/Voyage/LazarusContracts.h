#pragma once
// Editor-only declarations. See GAME_DERIVED_SOURCES.md for the runtime owners.
#include "Components/SceneComponent.h"
#include "GameFramework/Actor.h"
#include "Subsystems/WorldSubsystem.h"
#include "LazarusContracts.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageBaseInventoryComponent : public USceneComponent
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintPure, Category="Inventory") int32 GetLastOccupiedSlot() const { return -1; }
    UFUNCTION(BlueprintCallable, Category="Inventory") int32 TransferSlot(UVoyageBaseInventoryComponent* SourceInventory,
        int32 SourceSlot, int32 TargetSlot, int32 TransferAmount) { return 0; }
};

UCLASS(BlueprintType)
class VOYAGE_API AVoyageLazarusPOD : public AActor
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Lazarus") bool bHasHumanCurrent = false;
};

class AVoyageLazarusRack;
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyageLazarusRackPodEjectedDelegate, AVoyageLazarusPOD*, HumanPod, AVoyageLazarusRack*, LazarusRack);

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API AVoyageLazarusRack : public AActor
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Lazarus") UVoyageBaseInventoryComponent* Inventory;
    UPROPERTY(BlueprintAssignable, Category="Lazarus") FVoyageLazarusRackPodEjectedDelegate OnPodEjected;
};

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnActorRestoredPersistentSubsystemDelegate, AActor*, Actor);
UCLASS(BlueprintType)
class VOYAGE_API UVoyagePersistentSubsystem : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintAssignable, Category="Persistence") FOnActorRestoredPersistentSubsystemDelegate OnActorRestored;
    UPROPERTY(BlueprintAssignable, Category="Persistence") FOnActorRestoredPersistentSubsystemDelegate OnActorSpawned;
};
