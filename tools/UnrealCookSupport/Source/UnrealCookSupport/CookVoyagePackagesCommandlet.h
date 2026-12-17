#pragma once

#include "Commandlets/Commandlet.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "CookVoyagePackagesCommandlet.generated.h"

// Keeps explicit inventories off the command line; Unreal owns the cook.
UCLASS()
class UCookVoyagePackagesCommandlet : public UCommandlet
{
    GENERATED_BODY()
public:
    UCookVoyagePackagesCommandlet();
    virtual int32 Main(const FString& Params) override;
};

// An editor Python commandlet can select packages after inspecting the project.
UCLASS()
class UVoyageCookLibrary : public UBlueprintFunctionLibrary
{
    GENERATED_BODY()
public:
    // Recreate public SCS templates on the overriding class before cooking.
    UFUNCTION(BlueprintCallable, Category="Cook")
    static bool PreserveInstanceTemplates(UClass* Child, UClass* Parent);

    UFUNCTION(BlueprintCallable, Category="Cook")
    static int32 CookPackages(const TArray<FString>& Packages);
};
