// Editor reflection from Voyage Steam 27024100 mappings. See GAME_DERIVED_SOURCES.md.
#pragma once

#include "VoyageBaseUserWidget.h"
#include "BoatHudContracts.h"
#include "VoyageInGameWidget.generated.h"

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API UVoyageInGameWidget : public UVoyageBaseUserWidget
{
    GENERATED_BODY()

public:
    UPROPERTY() TObjectPtr<UObject> LeftStack{};
    UPROPERTY() TObjectPtr<UObject> RightStack{};
    UPROPERTY() TObjectPtr<UObject> CentralActionRoot{};
    UPROPERTY() TObjectPtr<UObject> CentralInputActionContainer{};
    UPROPERTY() TObjectPtr<UObject> DynamicLayerWidget{};

    UFUNCTION(BlueprintImplementableEvent)
    void PostInterfaceSettingsChanged(const FVoyageCustomGameUserSettings& CustomSettings);
};
