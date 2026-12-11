// Editor declarations for the unversioned cable and socket exports. No gameplay implementation.
#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Engine/DataAsset.h"
#include "Engine/EngineTypes.h"
#include "Components/MeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/AudioComponent.h"
#include "Components/SphereComponent.h"
#include "Components/BoxComponent.h"
#include "ModulesConnectCable.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FCableEvent);
UCLASS()
class VOYAGE_API UVoyageItemCable : public UDataAsset
{
    GENERATED_BODY()
};

UENUM()
enum class EVoyageCableSimMode : uint8 { Verlet = 0, Immediate = 1 };
UENUM()
enum class EModuleResourceType : uint8 { Electricity = 0, Petrol = 1, Oil = 2, SaltWater = 3, FreshWater = 4, PhysicalEnergy = 5, Data = 6, Custom1 = 7, Custom2 = 8, Custom3 = 9, Methane = 10, Oxygen = 11, Steam = 12, Worker = 13, Unknown = 14, Mooring = 15, Diesel = 16, CarbonDioxide = 17, Heat = 18, Count = 19 };

USTRUCT()
struct FVoyagePackedTransform
{
    GENERATED_BODY()
public:
};

USTRUCT()
struct FVoyageCableImmediateSettings
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") float MassPerMeter;
    UPROPERTY(EditAnywhere, Category="Voyage") float CollisionRadiusScale;
    UPROPERTY(EditAnywhere, Category="Voyage") float Friction;
    UPROPERTY(EditAnywhere, Category="Voyage") float Restitution;
    UPROPERTY(EditAnywhere, Category="Voyage") float LinearDamping;
    UPROPERTY(EditAnywhere, Category="Voyage") float AngularDamping;
    UPROPERTY(EditAnywhere, Category="Voyage") float BendStiffness;
    UPROPERTY(EditAnywhere, Category="Voyage") float BendDamping;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 PositionIterations;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 VelocityIterations;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 ProjectionIterations;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxStepTime;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 MaxSubsteps;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bEnableCCD;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxDepenetrationVelocity;
    UPROPERTY(EditAnywhere, Category="Voyage") float ContactImpulseScale;
};

USTRUCT()
struct FVoyageCableParticle
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") FVector Position;
    UPROPERTY(EditAnywhere, Category="Voyage") FVector OldPosition;
    UPROPERTY(EditAnywhere, Category="Voyage") FVector3f Velocity;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> MovementBase;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> Component;
    UPROPERTY(EditAnywhere, Category="Voyage") float ComponentTimer;
    UPROPERTY(EditAnywhere, Category="Voyage") float Impulse;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bFree;
};

USTRUCT()
struct FCableParticleVoyage
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") FVector Position;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bFree;
};

UCLASS(Blueprintable)
class VOYAGE_API UVoyagePersistentActorComponent : public UActorComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") uint64 PersistentUniqueId;
    UPROPERTY(EditAnywhere, Category="Voyage") uint64 PersistentUniqueIdRuntime;
    UPROPERTY(EditAnywhere, Category="Voyage") FName RuntimeGrid;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAlwaysPersistTransform;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAlwaysPersist;
    UPROPERTY(EditAnywhere, Category="Voyage") uint8 ReplacePolicy;
    UPROPERTY(EditAnywhere, Category="Voyage") FName OverrideZoneId;
    UPROPERTY(EditAnywhere, Category="Voyage") FName LastStoredZoneId;
    UPROPERTY(EditAnywhere, Category="Voyage") FName CurrentRuntimeZoneId;
    UPROPERTY(EditAnywhere, Category="Voyage") FPrimaryAssetId RuntimePrimaryAssetId;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> RuntimeActorClass;
};

UCLASS(Blueprintable)
class VOYAGE_API UVoyageCableComponent : public UMeshComponent
{
    GENERATED_BODY()
public:
    virtual FPrimitiveSceneProxy* CreateSceneProxy() override { return nullptr; }
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAttachStart;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAttachEnd;
    UPROPERTY(EditAnywhere, Category="Voyage") FComponentReference AttachEndTo;
    UPROPERTY(EditAnywhere, Category="Voyage") FName AttachEndToSocketName;
    UPROPERTY(EditAnywhere, Category="Voyage") FVector EndLocation;
    UPROPERTY(EditAnywhere, Category="Voyage") float LongRangeAttachmentStiffness;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableLengthCurrent;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 NumSegments;
    UPROPERTY(EditAnywhere, Category="Voyage") float SubstepTime;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 SubSteps;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 SolverIterations;
    UPROPERTY(EditAnywhere, Category="Voyage") float ConstraintMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") float Drag;
    UPROPERTY(EditAnywhere, Category="Voyage") float InternalFriction;
    UPROPERTY(EditAnywhere, Category="Voyage") float StiffnessMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") float AttachmentStiffnessMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bUseSubstepping;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bSkipCableUpdateWhenNotVisible;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bSkipCableUpdateWhenNotOwnerRecentlyRendered;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAttachNextParticles;
    UPROPERTY(EditAnywhere, Category="Voyage") float WindStrength;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bEnableCollision;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bEnableCableToCableCollision;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bEnableWakeUp;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bDisableSimulation;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bForceUpdate;
    UPROPERTY(EditAnywhere, Category="Voyage") EVoyageCableSimMode SimMode;
    UPROPERTY(EditAnywhere, Category="Voyage") FVoyageCableImmediateSettings ImmediateSettings;
    UPROPERTY(EditAnywhere, Category="Voyage") float CollisionFriction;
    UPROPERTY(EditAnywhere, Category="Voyage") float CollisionFrictionStatic;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 TessellationMultiplierMax;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 TessellationMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") FVector CableForce;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableGravityScale;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableWidth;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 NumSides;
    UPROPERTY(EditAnywhere, Category="Voyage") float TileMaterial;
    UPROPERTY(EditAnywhere, Category="Voyage") FVector Velocity;
    UPROPERTY(EditAnywhere, Category="Voyage") TArray<FVoyageCableParticle> Particles;
    UPROPERTY(EditAnywhere, Category="Voyage") float AttackImpulseMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") TSet<TObjectPtr<UObject>> IgnoreActors;
    UPROPERTY(EditAnywhere, Category="Voyage") TArray<TObjectPtr<UObject>> SnapComponents;
    UPROPERTY(EditAnywhere, Category="Voyage") TMap<TWeakObjectPtr<UObject>, FTransform> ComponentTransforms;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> OverlapActor;
};

UCLASS(Blueprintable)
class VOYAGE_API AUtilityCable : public AActor
{
    GENERATED_BODY()
public:
    AUtilityCable();
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<USceneComponent> Root;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<USphereComponent> SphereA;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UVoyageCableComponent> Cable;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<USphereComponent> SphereB;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UVoyagePersistentActorComponent> PersistentActorComponent;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableExtraLength;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> Origin;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> Target;
    UPROPERTY(EditAnywhere, Category="Voyage") uint32 OriginComponentID;
    UPROPERTY(EditAnywhere, Category="Voyage") uint32 TargetComponentID;
};

UCLASS(Blueprintable)
class VOYAGE_API AModulesConnectCable : public AUtilityCable
{
    GENERATED_BODY()
public:
    AModulesConnectCable();
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UStaticMeshComponent> ConnectorMeshA;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UStaticMeshComponent> ConnectorMeshB;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UAudioComponent> AudioComponent;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UAudioComponent> AudioComponentExtend;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CreateSnapAudio;
    UPROPERTY(EditAnywhere, Category="Voyage") float Bandwidth;
    UPROPERTY(EditAnywhere, Category="Voyage") float ForcedFlow;
    UPROPERTY(EditAnywhere, Category="Voyage") FText BlockedErrorText;
    UPROPERTY(EditAnywhere, Category="Voyage") FText InvalidAttachmentText;
    UPROPERTY(EditAnywhere, Category="Voyage") FText AttachText;
    UPROPERTY(EditAnywhere, Category="Voyage") FText DetachText;
    UPROPERTY(EditAnywhere, Category="Voyage") FCableEvent OnCableConnectionChangedDelegate;
    UPROPERTY(EditAnywhere, Category="Voyage") FCableEvent OnCableReelInDelegate;
    UPROPERTY(EditAnywhere, Category="Voyage") float FlowDirection;
    UPROPERTY(EditAnywhere, Category="Voyage") float FlowPosition;
    UPROPERTY(EditAnywhere, Category="Voyage") float FlowStrength;
    UPROPERTY(EditAnywhere, Category="Voyage") float FlowStrengthPitchMul;
    UPROPERTY(EditAnywhere, Category="Voyage") float FlowStrengthVolumeMul;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxAudioDistance;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxPitch;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxVolume;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bMooringCable;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> MountCableAction;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> UnmountCableAction;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableStrengthMax;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableStrength;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableStretchForceMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableStretchForceOffset;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAllowAddSegments;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAllowRemoveSegments;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float MaxLengthBase;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 MinSegments;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableSegmentLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float PlugCollisionLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float MinSegmentLengthScale;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bCanSnapFromStretching;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableSnapLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float CableTightness;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIntegratedCable;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> SpawnedAttachments[2];
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UStaticMesh> SocketFreeMesh;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UStaticMesh> SocketConnectedMesh;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CableInputMaterial;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CableOutputMaterial;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CableBalanceMaterial;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CableNoStateMaterial;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 CableConnectionMaterialIndex;
    UPROPERTY(EditAnywhere, Category="Voyage") TMap<EModuleResourceType, FLinearColor> ResourceFlowColors;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UVoyageItemCable> CableItem;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> SnapItem;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 ItemsConsumed;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bDisconnectedA;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bDisconnectedB;
    UPROPERTY(EditAnywhere, Category="Voyage") uint64 ModuleIDA;
    UPROPERTY(EditAnywhere, Category="Voyage") uint64 ModuleIDB;
    UPROPERTY(EditAnywhere, Category="Voyage") uint32 SocketIDA;
    UPROPERTY(EditAnywhere, Category="Voyage") uint32 SocketIDB;
    UPROPERTY(EditAnywhere, Category="Voyage") TArray<FCableParticleVoyage> CableParticles;
    UPROPERTY(EditAnywhere, Category="Voyage") float SavedSegmentLength;
    UPROPERTY(EditAnywhere, Category="Voyage") float SegmentLengthScale;
    UPROPERTY(EditAnywhere, Category="Voyage") FVoyagePackedTransform SphereATransform;
    UPROPERTY(EditAnywhere, Category="Voyage") FVoyagePackedTransform SphereBTransform;
    UPROPERTY(EditAnywhere, Category="Voyage") FTransform CableSavedTransform;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsConnected;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsSleeping;
    UPROPERTY(EditAnywhere, Category="Voyage") uint8 DirectionA;
    UPROPERTY(EditAnywhere, Category="Voyage") uint8 DirectionB;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CachedSocketA;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> CachedSocketB;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> ModuleSubsystem;
};

UENUM()
enum class EModuleSocketType : uint8 { ST_Any = 0, ST_Input = 1, ST_Output = 2, ST_Max = 3 };
UENUM()
enum class EModuleResourceCategory : uint8 { Unknown = 0, Electricity = 1, Water = 2, Gas = 3, Data = 4, Mooring = 5, Fuel = 6, Count = 7 };
USTRUCT()
struct FModuleSocketBandwidth
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") float Input;
    UPROPERTY(EditAnywhere, Category="Voyage") float Output;
    UPROPERTY(EditAnywhere, Category="Voyage") float ItemBandwidthInKg;
};

USTRUCT()
struct FModuleSocketIOData
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") EModuleSocketType Type;
    UPROPERTY(EditAnywhere, Category="Voyage") EModuleResourceType ResourceType;
    UPROPERTY(EditAnywhere, Category="Voyage") FModuleSocketBandwidth Bandwidth;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIgnoreCableBandwidth;
    UPROPERTY(EditAnywhere, Category="Voyage") uint8 DefaultDirection;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bBalanceResourceLevels;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bMatchByResourceCategory;
    UPROPERTY(EditAnywhere, Category="Voyage") EModuleResourceCategory ResourceCategory;
    UPROPERTY(EditAnywhere, Category="Voyage") TSet<EModuleResourceType> AdditionalAcceptedResourceTypes;
};

USTRUCT()
struct FModuleCustomRequirement
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") FText Text;
    UPROPERTY(EditAnywhere, Category="Voyage") bool RequirementMet;
    UPROPERTY(EditAnywhere, Category="Voyage") bool Required;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> TargetComponent;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> TargetObject;
    UPROPERTY(EditAnywhere, Category="Voyage") int32 Flags;
    UPROPERTY(EditAnywhere, Category="Voyage") bool Persistent;
};

USTRUCT()
struct FVoyageConnectedSocketsCache
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") TMap<TObjectPtr<UObject>, TObjectPtr<UObject>> ConnectedSockets;
    UPROPERTY(EditAnywhere, Category="Voyage") TArray<TObjectPtr<UObject>> ConnectedSocketsArray;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsCached;
};

UCLASS(Blueprintable)
class VOYAGE_API UModuleSocketComponent : public UBoxComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> MountedCableSelector;
    UPROPERTY(EditAnywhere, Category="Voyage") float ItemTransferTimer;
    UPROPERTY(EditAnywhere, Category="Voyage") uint32 SocketID;
    UPROPERTY(EditAnywhere, Category="Voyage") float LeakMultiplier;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAddModuleRequirement;
    UPROPERTY(EditAnywhere, Category="Voyage") FModuleCustomRequirement CustomRequirement;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAutoInitialize;
    UPROPERTY(EditAnywhere, Category="Voyage") FModuleSocketIOData Port;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bAcceptsSignals;
    UPROPERTY(EditAnywhere, Category="Voyage") FName OwningModule;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bStandalone;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsVirtual;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsVirtualGrouped;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bIsVirtualShareToGroup;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> ConnectSound;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> DisconnectSound;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> SwitchDirectionSound;
    UPROPERTY(EditAnywhere, Category="Voyage") FCableEvent OnSocketConnectionChanged;
    UPROPERTY(EditAnywhere, Category="Voyage") float ResourcesTransferredLastFrame;
    UPROPERTY(EditAnywhere, Category="Voyage") float ResourcesTransferredLastFrameAbsolute;
    UPROPERTY(EditAnywhere, Category="Voyage") uint8 ResourcesTransferredLastFrameType;
    UPROPERTY(EditAnywhere, Category="Voyage") float ResourceTransferPerSecond;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UVoyageItemCable> IntegratedCable;
    UPROPERTY(EditAnywhere, Category="Voyage") float IntegratedCableLength;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> IntegratedCablePlaceholderMesh;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> ConnectedToSocket;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> ModuleOwner;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> ModuleOwnerOriginal;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> ConnectionCable;
    UPROPERTY(EditAnywhere, Category="Voyage") TWeakObjectPtr<UObject> MountedCable;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> SocketCollisionBox;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> NiagaraFX;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> NiagaraFXLeak;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> NiagaraFXLeakSystem;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> NiagaraFXSystem;
    UPROPERTY(EditAnywhere, Category="Voyage") FVoyageConnectedSocketsCache ConnectedSocketsCache[3];
};

UCLASS(Blueprintable, meta=(BlueprintSpawnableComponent))
class VOYAGE_API UVoyageModuleSocketViewComponent : public UModuleSocketComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> Socket;
    UPROPERTY(EditAnywhere, Category="Voyage") TObjectPtr<UObject> mesh;
    UPROPERTY(EditAnywhere, Category="Voyage") TSoftObjectPtr<UObject> DataAsset;
    UPROPERTY(EditAnywhere, Category="Voyage") bool bMultiplyScale;
};
