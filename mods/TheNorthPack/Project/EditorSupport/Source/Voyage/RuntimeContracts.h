#pragma once
#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "Blueprint/UserWidget.h"
#include "GameFramework/Character.h"
#include "GameFramework/PlayerController.h"
#include "Components/ActorComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Subsystems/WorldSubsystem.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "RuntimeContracts.generated.h"

DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnCharacterValueDelegate,float,Value);
USTRUCT(BlueprintType) struct VOYAGE_API FVoyageLocatorProperties {
    GENERATED_BODY()
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) FString Group;
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) FString Name;
};
UENUM(BlueprintType) enum class EVoyageLocatorType:uint8 { Unknown=0, Location=5 };
UCLASS(BlueprintType) class VOYAGE_API AVoyageBaseCharacter : public ACharacter {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintAssignable) FOnCharacterValueDelegate OnCharacterTemperatureChanged;
};
UCLASS(BlueprintType) class VOYAGE_API AVoyageCharacter : public AVoyageBaseCharacter { GENERATED_BODY() };
UCLASS() class VOYAGE_API UVoyageMiscBlueprintFunctionLibrary : public UBlueprintFunctionLibrary {
    GENERATED_BODY()
public:
    UFUNCTION(Category="TheNorthPack", BlueprintPure) static AVoyageCharacter* GetCharacterOrDriver(APawn* NewPawn) {return nullptr;}
};
UENUM(BlueprintType) enum class EVoyageSurvivalAttributeType : uint8 { Unknown=0, Temperature=1 };
UCLASS(BlueprintType) class VOYAGE_API UVoyageSurvivalComponent : public UActorComponent {
    GENERATED_BODY()
public:
    UFUNCTION(Category="TheNorthPack", BlueprintCallable) bool GetAttributeValue(EVoyageSurvivalAttributeType InType, float& OutValue) {return false;}
};
UCLASS(BlueprintType) class VOYAGE_API AVoyagePlayerController : public APlayerController {
    GENERATED_BODY()
public:
    UFUNCTION(Category="TheNorthPack", BlueprintPure) UVoyageSurvivalComponent* GetSurvivalComponent() {return nullptr;}
};
DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FVoyageLocatorVisitDelegate, AVoyagePlayerController*, Visitor, FString, InHashKey);
UCLASS(BlueprintType) class VOYAGE_API UVoyageLocatorSubsystem : public UWorldSubsystem {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintAssignable) FVoyageLocatorVisitDelegate OnLocatorArrive;
    UPROPERTY(Category="TheNorthPack", BlueprintAssignable) FVoyageLocatorVisitDelegate OnLocatorDeparture;
    UFUNCTION(Category="TheNorthPack", BlueprintPure) bool IsInsideLocator(const FVector& InLocation, const FString& InHashKey) {return false;}
    UFUNCTION(Category="TheNorthPack", BlueprintPure) TMap<FString,float> FindNearByLocator(const FVector& InLocation,float Radius,EVoyageLocatorType InType){return {};}
    UFUNCTION(Category="TheNorthPack", BlueprintCallable) bool GetLocatorProperties(FString Identifier,FVoyageLocatorProperties& OutProperties){return false;}
};
UCLASS(BlueprintType) class VOYAGE_API UVoyageBaseUserWidget : public UUserWidget { GENERATED_BODY() };
UCLASS(BlueprintType) class VOYAGE_API UVoyageCharacterBatteryWidget : public UVoyageBaseUserWidget {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintReadWrite) float TemperatureBaseValue;
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) TObjectPtr<class UTextBlock> TemperatureTB;
    UFUNCTION(Category="TheNorthPack", BlueprintCallable) void OnCharacterTemperatureChanged(float InValue) {}
};
UCLASS(BlueprintType) class VOYAGE_API UVoyageModuleHeaterComponent : public UActorComponent {
    GENERATED_BODY()
public:
    UFUNCTION(Category="TheNorthPack", BlueprintPure) float GetHeatFraction() const {return 0;}
};
UCLASS(BlueprintType) class VOYAGE_API AVoyageModuleHeaterActor : public AActor {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) TObjectPtr<class UStaticMeshComponent> RootMesh;
    UFUNCTION(Category="TheNorthPack", BlueprintPure) UVoyageModuleHeaterComponent* GetHeaterComponent() const {return nullptr;}
};
UCLASS(BlueprintType) class VOYAGE_API UVoyageBaseDataAsset : public UPrimaryDataAsset { GENERATED_BODY() };
UCLASS(BlueprintType) class VOYAGE_API UVoyagePreset : public UVoyageBaseDataAsset { GENERATED_BODY() };
UCLASS(BlueprintType) class VOYAGE_API UVoyageWeatherPreset : public UVoyagePreset { GENERATED_BODY() };

UCLASS(BlueprintType) class VOYAGE_API UVoyageWeatherVolume : public USceneComponent {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) TObjectPtr<UVoyageWeatherPreset> WeatherPreset;
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) float Radius;
};

UCLASS(BlueprintType) class VOYAGE_API AVoyageWeatherVolumeActor : public AActor {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintReadOnly) TObjectPtr<UVoyageWeatherVolume> Volume;
};

UCLASS(BlueprintType) class VOYAGE_API UVoyageTemperatureSubsystem : public UTickableWorldSubsystem {
    GENERATED_BODY()
public:
    UFUNCTION(Category="TheNorthPack", BlueprintPure) float GetFeltTemperatureAt(const FVector& Location) const {return 0;}
};
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FOnActorRestoredPersistentSubsystemDelegate,AActor*,Actor);
UCLASS(BlueprintType) class VOYAGE_API UVoyagePersistentSubsystem : public UTickableWorldSubsystem {
    GENERATED_BODY()
public:
    UPROPERTY(Category="TheNorthPack", BlueprintAssignable) FOnActorRestoredPersistentSubsystemDelegate OnActorRestored;
};
