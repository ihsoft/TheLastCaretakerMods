#pragma once

#include "Engine/DataAsset.h"
#include "VoyagePrimaryAsset.generated.h"

// Editor mirror for /Script/Voyage. The mapping producer checks these fields.
UCLASS(BlueprintType)
class VOYAGE_API UVoyageBaseDataAsset : public UPrimaryDataAsset
{
    GENERATED_BODY()

public:
    UVoyageBaseDataAsset();
    virtual FPrimaryAssetId GetPrimaryAssetId() const override;

    UPROPERTY(EditAnywhere, Category="Voyage") FPrimaryAssetType Type;
    UPROPERTY(EditAnywhere, Category="Voyage") FName PrimaryAssetNameOverride;
    UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Voyage") FText Name;
    UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Voyage") FText Description;
    UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Voyage") FText DescriptionFooter;
};
