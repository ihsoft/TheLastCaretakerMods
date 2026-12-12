#pragma once
// Editor-only object identity for the external rack item. No item data is cooked
// from this stub; the producer patches the real stock package (Steam27024100).
#include "Engine/DataAsset.h"
#include "RackItemReference.generated.h"

UCLASS(BlueprintType)
class VOYAGE_API UVoyageBaseDataAsset : public UPrimaryDataAsset
{ GENERATED_BODY() };
UCLASS(BlueprintType)
class VOYAGE_API UVoyageItemBase : public UVoyageBaseDataAsset
{ GENERATED_BODY() };
UCLASS(BlueprintType)
class VOYAGE_API UVoyageItem : public UVoyageItemBase
{ GENERATED_BODY() };
