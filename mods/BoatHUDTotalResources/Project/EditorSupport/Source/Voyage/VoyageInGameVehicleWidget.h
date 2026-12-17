// Editor reflection from Voyage Steam 27024100 mappings. See GAME_DERIVED_SOURCES.md.
#pragma once

#include "VoyageInGameWidget.h"
#include "BoatHudContracts.h"
#include "VoyageInGameVehicleWidget.generated.h"

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API UVoyageInGameVehicleWidget : public UVoyageInGameWidget
{
    GENERATED_BODY()

public:
    UPROPERTY() int32 SpeedMininumDigits{};
    UPROPERTY() float SpeedMaxInMeters{};
    UPROPERTY() float SpeedMinAngle{};
    UPROPERTY() float SpeedMaxAngle{};
    UPROPERTY() float ThrottleMinAngle{};
    UPROPERTY() float ThrottleMaxAngle{};
    UPROPERTY() float SteeringMinAngle{};
    UPROPERTY() float SteeringMaxAngle{};
    UPROPERTY() bool bSteeringShortFormat{};
    UPROPERTY() bool bSteeringAngleText{};
    UPROPERTY() bool bMileageShortFormat{};
    UPROPERTY() bool bMileageUseLargeNumbers{};
    UPROPERTY() int32 MileageMaxDecimals{};
    UPROPERTY() TObjectPtr<UObject> SpeedTb{};
    UPROPERTY() TObjectPtr<UObject> SpeedAngleOL{};
    UPROPERTY() TObjectPtr<UObject> SpeedSlider{};
    UPROPERTY() TObjectPtr<UObject> SpeedRadialSlider{};
    UPROPERTY() TObjectPtr<UObject> GearTb{};
    UPROPERTY() TObjectPtr<UObject> ThrottleTB{};
    UPROPERTY() TObjectPtr<UObject> ThrottleAngleOL{};
    UPROPERTY() TObjectPtr<UObject> ThrottleSlider{};
    UPROPERTY() TObjectPtr<UObject> ThrottleRadialSlider{};
    UPROPERTY() TObjectPtr<UObject> SteeringTB{};
    UPROPERTY() TObjectPtr<UObject> SteeringAngleOL{};
    UPROPERTY() TObjectPtr<UObject> SteeringSlider{};
    UPROPERTY() TObjectPtr<UObject> SteeringRadialSlider{};
    UPROPERTY() TObjectPtr<UObject> RPMTB{};
    UPROPERTY() TObjectPtr<UObject> RPMAngleOL{};
    UPROPERTY() TObjectPtr<UObject> MileageTb{};
    UPROPERTY() TObjectPtr<UObject> PowerTB{};
    UPROPERTY() TObjectPtr<UObject> BatteryWidget{};
};
