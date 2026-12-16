#pragma once

#include "CoreMinimal.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "Internationalization/StringTable.h"
#include "Engine/DataAsset.h"
#include "StockBlueprintLibrary.generated.h"

UCLASS()
class UStockBlueprintLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Stock")
    static UDataAsset* CopyStockDataAsset(UDataAsset* Source, const FString& Destination);

    UFUNCTION(BlueprintCallable, Category="Stock")
    static FString ReadField(UObject* Object, FName Field);

    UFUNCTION(BlueprintCallable, Category="Stock")
    static bool WriteField(UObject* Object, FName Field, const FString& Value);

    UFUNCTION(BlueprintCallable, Category="Stock")
    static UActorComponent* AddTemplate(UBlueprint* Blueprint, UClass* ComponentClass, FName Variable, const FString& Guid, FName NodeName);

    UFUNCTION(BlueprintCallable, Category="Stock")
    static bool CreateHandler(UBlueprint* Blueprint);

    UFUNCTION(BlueprintCallable, Category="Stock")
    static void AddTableKey(UStringTable* Table, const FString& Key);
};
