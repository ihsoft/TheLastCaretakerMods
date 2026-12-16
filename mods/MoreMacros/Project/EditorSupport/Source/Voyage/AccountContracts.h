#pragma once
// Editor-only subset of the reflected account types for Steam 27024100.
#include "GameFramework/SaveGame.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "AccountContracts.generated.h"

USTRUCT(BlueprintType)
struct VOYAGE_API FVoyageMacro
{
    GENERATED_BODY()
    UPROPERTY(BlueprintReadOnly, Category="Macros") FPrimaryAssetId MacroItem;
    UPROPERTY(BlueprintReadOnly, Category="Macros") int32 InputSlot = INDEX_NONE;
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageAccountSave : public USaveGame
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Macros") TArray<FVoyageMacro> Macros;
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageAccountSubsystem : public UGameInstanceSubsystem
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Macros") TObjectPtr<UVoyageAccountSave> Save;
};
