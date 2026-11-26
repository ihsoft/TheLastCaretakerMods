#pragma once
// Editor-only read contracts from Steam 25982825 mappings and native registration.
// The game supplies the full structure and component implementation at runtime.
#include "CoreMinimal.h"
#include "Components/SceneComponent.h"
#include "Blueprint/UserWidget.h"
#include "StableGyroLocatorContracts.generated.h"

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageLocatorProperties
{
    GENERATED_BODY()
    UPROPERTY(BlueprintReadOnly, Category="Map") FString Group;
    UPROPERTY(BlueprintReadOnly, Category="Map") FString Name;
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageLocatorComponent : public USceneComponent
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Map") FVoyageLocatorProperties properties;
};

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API UVoyageLocatorIndicatorWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Map") TObjectPtr<class UTextBlock> LocatorNameTB;
    UPROPERTY(BlueprintReadOnly, Category="Map") TObjectPtr<class UTextBlock> LocatorDistanceTB;
    UFUNCTION(BlueprintPure, Category="Map")
    UVoyageLocatorComponent* GetLocatorComponent() const { return nullptr; }
};
