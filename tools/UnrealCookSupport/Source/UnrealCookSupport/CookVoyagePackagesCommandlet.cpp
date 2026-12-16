#include "CookVoyagePackagesCommandlet.h"

#include "HAL/FileManager.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/ConfigCacheIni.h"
#include "Misc/FileHelper.h"
#include "Templates/UnrealTemplate.h"
#include "Misc/PackageName.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "UObject/PackageFileSummary.h"
#include "UObject/StrongObjectPtr.h"
#include "UObject/UObjectGlobals.h"

namespace
{
constexpr TCHAR ManifestArgument[] = TEXT("PackageManifest=");
constexpr TCHAR DirectPackageArgument[] = TEXT("Package=");
constexpr TCHAR UnversionedSwitch[] = TEXT("unversioned");
constexpr TCHAR StockCookClass[] = TEXT("/Script/UnrealEd.CookCommandlet");
constexpr TCHAR PackageListPrefix[] = TEXT(" -Package=");
constexpr TCHAR PackageSeparator[] = TEXT("+");
constexpr TCHAR GameRoot[] = TEXT("/Game/");
constexpr TCHAR CookedPlatform[] = TEXT("Cooked/Windows");
constexpr TCHAR ContentDirectory[] = TEXT("Content");

int32 CookInventory(TArray<FString> Packages, const FString& Params);
}

UCookVoyagePackagesCommandlet::UCookVoyagePackagesCommandlet()
{
    IsClient = false;
    IsEditor = true;
    IsServer = false;
    LogToConsole = true;
}

int32 UCookVoyagePackagesCommandlet::Main(const FString& Params)
{
    FString ManifestPath;
    FString DirectPackage;
    TArray<FString> Packages;
    if (!FParse::Value(*Params, ManifestArgument, ManifestPath) ||
        FParse::Value(*Params, DirectPackageArgument, DirectPackage) ||
        !FFileHelper::LoadFileToStringArray(Packages, *ManifestPath) || Packages.IsEmpty())
    {
        UE_LOG(LogTemp, Error, TEXT("Supply one nonempty package manifest, without a direct Package argument."));
        return 1;
    }
    return CookInventory(MoveTemp(Packages), Params);
}

int32 UVoyageCookLibrary::CookPackages(const TArray<FString>& Packages)
{
    const FString Params = FCommandLine::Get();
    FString DirectPackage;
    if (!IsRunningCookCommandlet() || Packages.IsEmpty() ||
        FParse::Value(*Params, DirectPackageArgument, DirectPackage))
    {
        UE_LOG(LogTemp, Error, TEXT("Expected a cook process and one explicit package inventory."));
        return 1;
    }
    return CookInventory(Packages, Params);
}

namespace
{
int32 CookInventory(TArray<FString> Packages, const FString& Params)
{
    TSet<FName> Seen;
    for (FString& Package : Packages)
    {
        Package.TrimStartAndEndInline();
        if (!Package.StartsWith(GameRoot) || !FPackageName::IsValidLongPackageName(Package) || Seen.Contains(FName(*Package)))
        {
            UE_LOG(LogTemp, Error, TEXT("Invalid or duplicated package: %s"), *Package);
            return 1;
        }
        Seen.Add(FName(*Package));
    }
    // Voyage Tools omits package versions but writes tagged properties. The legacy
    // PowerShell producer still uses the stock cooker's original switch semantics.
    const bool bProjectCook = FParse::Param(*Params, TEXT("VoyageProjectCook"));
    const bool bUnversioned = FParse::Param(*Params, UnversionedSwitch);
    if (bProjectCook)
    {
        // Only configure the cook target after editor startup. Disabling the
        // host reader in DefaultEngine.ini breaks loading of editor resources.
        FString Platform;
        if (!bUnversioned || !FParse::Value(*Params, TEXT("TargetPlatform="), Platform) || Platform.IsEmpty())
        {
            UE_LOG(LogTemp, Error, TEXT("Voyage project cook requires -unversioned and a target platform"));
            return 1;
        }
        FConfigFile* Target = FConfigCacheIni::ForPlatform(FName(*Platform))->FindConfigFile(GEngineIni);
        if (!Target)
        {
            UE_LOG(LogTemp, Error, TEXT("Missing target engine config for %s"), *Platform);
            return 1;
        }
        Target->SetString(TEXT("Core.System"), TEXT("CanUseUnversionedPropertySerialization"), TEXT("False"));
    }
    UClass* CookClass = LoadObject<UClass>(nullptr, StockCookClass);
    if (!CookClass || !CookClass->IsChildOf(UCommandlet::StaticClass())) return 1;
    TStrongObjectPtr<UCommandlet> Cook(NewObject<UCommandlet>(GetTransientPackage(), CookClass));
    if (!Cook) return 1;
    const int32 Result = Cook->Main(Params + PackageListPrefix + FString::Join(Packages, PackageSeparator));
    if (Result != 0) return Result;

    const bool bUnversionedProperties = bUnversioned && !bProjectCook;
    // These headers were just written by this engine. No cooked objects are loaded.
    TGuardValue<int32> AllowFreshUnversionedHeaders(GAllowUnversionedContentInEditor, true);
    for (const FString& Package : Packages)
    {
        FString Relative = Package;
        Relative.RemoveFromStart(GameRoot);
        const FString MapExtension = FPackageName::GetMapPackageExtension();
        const bool bWorld = FPaths::FileExists(FPaths::ProjectContentDir() / (Relative + MapExtension));
        const FString File = FPaths::Combine(FPaths::ProjectSavedDir(), CookedPlatform,
            FApp::GetProjectName(), ContentDirectory, Relative) +
            (bWorld ? MapExtension : FPackageName::GetAssetPackageExtension());
        TUniquePtr<FArchive> Reader(IFileManager::Get().CreateFileReader(*File));
        if (!Reader)
        {
            UE_LOG(LogTemp, Error, TEXT("Cook did not produce requested package: %s"), *File);
            return 1;
        }
        FPackageFileSummary Summary;
        *Reader << Summary;
        if (Reader->IsError() || (bProjectCook && !Summary.bUnversioned)
            || bool(Summary.GetPackageFlags() & PKG_UnversionedProperties) != bUnversionedProperties)
        {
            UE_LOG(LogTemp, Error, TEXT("Unexpected package version or property serialization: %s"), *File);
            return 1;
        }
    }
    return 0;
}
}
