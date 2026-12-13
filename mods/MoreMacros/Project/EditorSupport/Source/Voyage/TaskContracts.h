#pragma once
// Editor declarations for Steam 27024100, UE 5.8. See BUILD.md for provenance.
#include "Components/SceneComponent.h"
#include "Components/ActorComponent.h"
#include "Engine/DataAsset.h"
#include "GameFramework/PlayerState.h"
#include "GameFramework/Character.h"
#include "Subsystems/WorldSubsystem.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Engine/Texture2D.h"
#include "TaskContracts.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageItem : public UPrimaryDataAsset
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Item") FText Name;
    UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Item") TObjectPtr<UTexture2D> Icon;
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TMap<UVoyageItem*, int32> Components;
};

// Editor-only declarations for the stock orchard Blueprint used by Harvest Pears.
UCLASS(BlueprintType)
class VOYAGE_API UVoyageItemSeed : public UVoyageItem
{
    GENERATED_BODY()
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageSeedFruitInfo : public UObject
{
    GENERATED_BODY()
};

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageSeedFruitGrowInfo
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Fruit") TSoftObjectPtr<UObject> ActorReference;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Fruit") float GrowTimer = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Fruit") UVoyageSeedFruitInfo* FruitReference = nullptr;
};

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API AVoyageFarmingSeedActor : public AActor
{
    GENERATED_BODY()
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageOctreeComponent : public UActorComponent
{
    GENERATED_BODY()
};

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageTaskSerializeData
{
    GENERATED_BODY()
    UPROPERTY(BlueprintReadOnly, Category="Tasks") int32 Amount = 0;
    UPROPERTY(BlueprintReadOnly, Category="Tasks") bool bShowInHud = false;
};

// Bytecode-only mirror. The macro constructs ItemCount and does not store this struct.
USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageItemData
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Item") int32 ItemCount = 0;
};
static_assert(sizeof(FVoyageTaskSerializeData) == 8);

UENUM(BlueprintType)
enum class EVoyageInventoryType : uint8
{
    Undefined, PlayerInventory, PlayerVault, Merchant_DEPRECATEAD, Container, Hidden
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageFabricatorComponent : public UActorComponent
{
    GENERATED_BODY()
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageBaseInventoryComponent : public USceneComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Inventory") EVoyageInventoryType Type;
    UPROPERTY(BlueprintReadOnly, Category="Inventory") bool bAllowNearbyQueries;
    UFUNCTION(BlueprintPure, Category="Inventory") int32 GetNumItems(UVoyageItem* Item) const { return 0; }
    UFUNCTION(BlueprintPure, Category="Inventory") int32 EstimateRemoveAmount(int32 SlotIndex, int32 ItemCount) const { return 0; }
    UFUNCTION(BlueprintCallable, Category="Inventory") void FindSlotsByItem(UVoyageItem* Item, TArray<int32>& OutSlotIndices) const {}
    UFUNCTION(BlueprintCallable, Category="Inventory") int32 TransferSlot(UVoyageBaseInventoryComponent* Source, int32 SourceSlot, int32 TargetSlot, int32 TransferAmount) { return 0; }
    UFUNCTION(BlueprintCallable, Category="Inventory")
    int32 AddItem(UVoyageItem* NewItem, const FVoyageItemData& InItemData,
                  bool bAllowStacking, bool bNotifyChanged) { return 0; }
    UFUNCTION(BlueprintCallable, Category="Inventory")
    int32 RemoveItem(UVoyageItem* RemovedItem, int32 RemoveCount,
                     int32 DesiredSlot, bool bNotifyChanged) { return 0; }
};

UCLASS(BlueprintType)
class VOYAGE_API AVoyageBaseCharacter : public ACharacter
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Inventory") UVoyageBaseInventoryComponent* WeightInventory;
};

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageRepairTaskPart
{
    GENERATED_BODY()
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TObjectPtr<UVoyageItem> Item;
    UPROPERTY(BlueprintReadOnly, Category="Tasks") int32 NeedAmount = 0;
    UPROPERTY(BlueprintReadOnly, Category="Tasks") int32 HaveAmount = 0;
};

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageRepairTask
{
    GENERATED_BODY()
    UPROPERTY() int32 Id = 0;
    UPROPERTY() TWeakObjectPtr<UObject> Target;
    // Native target identity occupies the gap before the HUD's task fields.
    uint8 TargetIdentity[20]{};
    UPROPERTY() bool bUnloaded = false;
    UPROPERTY() TObjectPtr<UVoyageItem> Item;
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TArray<FVoyageRepairTaskPart> Parts;
    UPROPERTY() float DamageLevel = 0;
};
static_assert(sizeof(FVoyageRepairTaskPart) == 16 && sizeof(FVoyageRepairTask) == 72);

UCLASS(BlueprintType)
class VOYAGE_API AVoyagePlayerState : public APlayerState
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TArray<FVoyageRepairTask> RepairTasks;
    UFUNCTION(BlueprintPure, Category="Tasks")
    void GetTasks(TMap<UPrimaryDataAsset*, FVoyageTaskSerializeData>& OutTaskObjects) const {}
};

UCLASS(BlueprintType)
class VOYAGE_API AVoyageCharacter : public AVoyageBaseCharacter
{
    GENERATED_BODY()
};

UCLASS(BlueprintType)
class VOYAGE_API AVoyageDynamicStaticMeshActor : public AActor
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, BlueprintNativeEvent, Category="Item") UVoyageItem* GetItem();
    virtual UVoyageItem* GetItem_Implementation() { return nullptr; }
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageLootSubsystem : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Inventory")
    void GetInventoryQuerySourceInventories(UObject* QuerySource, TArray<UVoyageBaseInventoryComponent*>& Inventories, bool Clear) {}
    virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UVoyageLootSubsystem, STATGROUP_Tickables); }
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyagePersistentSubsystem : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Persistence")
    void DestroyActor(AActor* Actor, bool bForce) {}
    virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UVoyagePersistentSubsystem, STATGROUP_Tickables); }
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

UCLASS(BlueprintType)
class VOYAGE_API UVoyageMacroSubsystem : public UGameInstanceSubsystem
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintPure, Category="Macros")
    bool GetInputSlotMacro(int32 InSlot, int32& OutMacroId, FText& OutName, UTexture2D*& OutIcon) const { return false; }
};
