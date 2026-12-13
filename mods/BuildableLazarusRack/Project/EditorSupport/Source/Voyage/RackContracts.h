#pragma once

// Editor declarations for named fields and calls in the tagged rack Blueprint.
// The installed game supplies the native implementations. See source-provenance.md.
#include "Components/BoxComponent.h"
#include "GameFramework/Actor.h"
#include "Subsystems/WorldSubsystem.h"
#include "RackItemReference.h"
#include "RackContracts.generated.h"

UENUM(BlueprintType)
enum class EModuleResourceType : uint8 { Electricity, Petrol, Oil, SaltWater, FreshWater };
UENUM(BlueprintType)
enum class EVoyageModuleState : uint8 { Off, Standby, On };
UENUM()
enum class EModuleResourceCategory : uint8 { Unknown, Electricity, Water, Gas, Data, Mooring, Fuel, Count };
UENUM()
enum class EVoyageModuleType : uint8 { Passive, Active };
USTRUCT(BlueprintType)
struct FModuleSocketBandwidth
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Socket") float Input = -1;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Socket") float Output = -1;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Socket") float ItemBandwidthInKg = 0;
};
USTRUCT(BlueprintType)
struct FModuleSocketIOData
{
    GENERATED_BODY()
    UPROPERTY() EModuleResourceType ResourceType = EModuleResourceType::Electricity;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Socket") FModuleSocketBandwidth Bandwidth;
    UPROPERTY() EModuleResourceCategory ResourceCategory = EModuleResourceCategory::Unknown;
};
USTRUCT()
struct FModuleConfigData
{
    GENERATED_BODY()
    UPROPERTY() bool bAutoStartModule = false;
    UPROPERTY() EVoyageModuleType ModuleType = EVoyageModuleType::Passive;
    UPROPERTY() bool bAcceptResourceOffer = false;
    UPROPERTY() bool bAcceptResourceOfferOff = false;
    UPROPERTY() bool bAcceptResourceOfferProduction = false;
};
class UVoyageModuleComponent;
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyageModuleCompPowerStateChanged,
    UVoyageModuleComponent*, SourceModule, bool, bHasPower);
UCLASS(BlueprintType)
class VOYAGE_API UVoyageModuleComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintAssignable, Category="Module") FVoyageModuleCompPowerStateChanged OnModulePowerStateChanged;
    UPROPERTY(EditAnywhere, Category="Module") TObjectPtr<UVoyageItem> ItemAsset;
    UPROPERTY(EditAnywhere, Category="Module") FModuleConfigData ConfigData;
    UFUNCTION(BlueprintCallable, Category="Module") void BroadcastConnectionsChanged() {}
    UFUNCTION(BlueprintCallable, Category="Module") void SetDesiredModuleState(EVoyageModuleState InState) {}
    UFUNCTION(BlueprintPure, Category="Module") bool HasPower() const { return false; }
};
UENUM(BlueprintType)
enum class EVoyageProcessCombine : uint8 { FirstAvailable, FillInOrder, All };
UENUM(BlueprintType)
enum class EVoyageConversionRunState : uint8 { Always, OnOrStandby, On };
USTRUCT(BlueprintType)
struct FVoyageModuleRecipe
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") TMap<EModuleResourceType,float> Inputs;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") TMap<EModuleResourceType,float> Outputs;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") float SpeedScale = 1;
};
USTRUCT(BlueprintType)
struct FVoyageModuleProcess
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") FName ID;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") TArray<FVoyageModuleRecipe> Recipes;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") EVoyageProcessCombine Combine = EVoyageProcessCombine::FirstAvailable;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") float Speed = 1;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") bool bRequiresPower = true;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") EVoyageConversionRunState RunIn = EVoyageConversionRunState::On;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") bool bApplyModifiers = false;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") bool bItemInputsByWeight = false;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") bool bRequired = false;
};
USTRUCT(BlueprintType)
struct FVoyageModuleProcessState
{
    GENERATED_BODY()
    UPROPERTY(BlueprintReadOnly, Category="Process") bool bEnabled = false;
    UPROPERTY(BlueprintReadOnly, Category="Process") float Throttle = 0;
    UPROPERTY(BlueprintReadOnly, Category="Process") double Cycles = 0;
    UPROPERTY(BlueprintReadOnly, Category="Process") double BoostedCycles = 0;
    UPROPERTY(BlueprintReadOnly, Category="Process") double CapCycles = 0;
};
UCLASS()
class VOYAGE_API UVoyageCustomModuleComponent : public UVoyageModuleComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Module") TMap<EModuleResourceType,double> ConsumptionsOn;
    UPROPERTY(EditAnywhere, Category="Module") TMap<EModuleResourceType,double> ConsumptionsStandby;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Module") TMap<EModuleResourceType,double> MaxResources;
    UPROPERTY(EditAnywhere, Category="Module") float AutomaticMaxResourceBuffer = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Process") TArray<FVoyageModuleProcess> Processes;
    UFUNCTION(BlueprintCallable, Category="Process") bool SetProcessEnabled(FName Id, bool bEnabled) { return false; }
    UFUNCTION(BlueprintPure, Category="Process") FVoyageModuleProcessState GetProcessState(FName Id) const { return {}; }
};
UCLASS()
class VOYAGE_API UVoyagePersistentActorComponent : public UActorComponent { GENERATED_BODY() };
UCLASS()
class VOYAGE_API UVoyageDestructibleObjectComponent : public UActorComponent { GENERATED_BODY() };
UCLASS(Blueprintable)
class VOYAGE_API AVoyageModuleActor : public AActor
{
    GENERATED_BODY()
public:
    AVoyageModuleActor(const FObjectInitializer& Init = FObjectInitializer::Get()) : Super(Init)
    {
        ModuleComponent = CreateDefaultSubobject<UVoyageModuleComponent>(TEXT("ModuleComponent"));
        PersistentComponent = CreateDefaultSubobject<UVoyagePersistentActorComponent>(TEXT("PersistentComponent"));
        DestructibleObjectComponent = CreateDefaultSubobject<UVoyageDestructibleObjectComponent>(TEXT("DestructibleObjectComponent"));
    }
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Module") TObjectPtr<UVoyageModuleComponent> ModuleComponent;
    UPROPERTY() TObjectPtr<UVoyagePersistentActorComponent> PersistentComponent;
    UPROPERTY() TObjectPtr<UVoyageDestructibleObjectComponent> DestructibleObjectComponent;
};
UCLASS()
class VOYAGE_API UModuleSocketComponent : public UBoxComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Socket") uint32 SocketID = 0;
    UPROPERTY(EditAnywhere, Category="Socket") bool bAutoInitialize = true;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Socket") FModuleSocketIOData Port;
};
UCLASS(ClassGroup=(Voyage), meta=(BlueprintSpawnableComponent))
class VOYAGE_API UVoyageModuleSocketViewComponent : public UModuleSocketComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Socket") TSoftObjectPtr<UObject> DataAsset;
};
class UVoyagePhysicalSnapSocketComponent;
UCLASS(BlueprintType)
class VOYAGE_API UVoyagePhysicalSnapSocket : public UObject
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Snap") TObjectPtr<UVoyagePhysicalSnapSocketComponent> Owner;
    UPROPERTY(BlueprintReadOnly, Category="Snap") TWeakObjectPtr<UVoyagePhysicalSnapSocket> AttachedToSocket;
};
UCLASS(ClassGroup=(Voyage), meta=(BlueprintSpawnableComponent))
class VOYAGE_API UVoyagePhysicalSnapSocketComponent : public USceneComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Snap") TArray<TObjectPtr<UVoyagePhysicalSnapSocket>> Sockets;
    UPROPERTY(EditAnywhere, Category="Snap") FString SocketTypeOverride;
    UPROPERTY(EditAnywhere, Category="Snap") TSoftObjectPtr<UObject> DataAsset;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Snap") bool bEnabled = true;
};
UCLASS(BlueprintType)
class VOYAGE_API AVoyageLazarusSeed : public AActor
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintPure, Category="Seed") bool IsRefrigerated() const { return false; }
    UFUNCTION(BlueprintPure, Category="Seed") int32 GetRemainingTimeUntilDeath() const { return 0; }
    UFUNCTION(BlueprintCallable, Category="Seed") void StartRefrigeration() {}
    UFUNCTION(BlueprintCallable, Category="Seed") void RemovedFromRefrigeration() {}
};
UCLASS(Blueprintable)
class VOYAGE_API AVoyageLazarusPOD : public AVoyageModuleActor
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintPure, Category="Pod") AVoyageLazarusSeed* GetSeed() const { return nullptr; }
    UPROPERTY(BlueprintReadOnly, Category="Pod") bool bHasHumanCurrent = false;
    UPROPERTY(BlueprintReadWrite, Category="Pod") bool bIsSeedRefrigeratedCurrent = false;
};
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyagePersistentSubsystemActorAttached,
    AActor*, Child, USceneComponent*, ParentComponent);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyagePersistentSubsystemActorDetached,
    AActor*, Child, USceneComponent*, ParentComponent);
UCLASS(BlueprintType)
class VOYAGE_API UVoyagePersistentSubsystem : public UTickableWorldSubsystem
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintAssignable, Category="Attachment") FVoyagePersistentSubsystemActorAttached OnActorAttached;
    UPROPERTY(BlueprintAssignable, Category="Attachment") FVoyagePersistentSubsystemActorDetached OnActorDetached;
    UFUNCTION(BlueprintCallable, Category="Attachment") bool AttachActor(AActor* Actor, USceneComponent* Parent, bool bWeld) { return false; }
    UFUNCTION(BlueprintCallable, Category="Attachment") void DetachActor(AActor* Actor, bool bEnablePhysics) {}
};
