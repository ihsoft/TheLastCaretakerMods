#pragma once

#include "Kismet/BlueprintFunctionLibrary.h"
#include "RailgunSettingsTest.generated.h"

UCLASS()
class RAILGUNEDITOR_API URailgunSettingsTest : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Railgun|Tests")
    static int32 ValidateSettings(const FString& SchemaPath, const FString& Output);
};
