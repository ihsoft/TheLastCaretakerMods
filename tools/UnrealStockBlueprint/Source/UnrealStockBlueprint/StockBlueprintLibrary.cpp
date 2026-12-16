#include "StockBlueprintLibrary.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Engine/Blueprint.h"
#include "Engine/SimpleConstructionScript.h"
#include "Engine/SCS_Node.h"
#include "Internationalization/StringTableCore.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Modules/ModuleManager.h"
#include "Serialization/MemoryReader.h"
#include "Serialization/MemoryWriter.h"
#include "Serialization/ObjectAndNameAsStringProxyArchive.h"
#include "Serialization/StructuredArchiveAdapters.h"
#include "Misc/Base64.h"

IMPLEMENT_MODULE(FDefaultModuleImpl, UnrealStockBlueprint)

UDataAsset* UStockBlueprintLibrary::CopyStockDataAsset(UDataAsset* Source, const FString& Destination)
{
    if (!Source || !Source->GetPackage()->HasAnyPackageFlags(PKG_Cooked | PKG_FilterEditorOnly)
        || !Destination.StartsWith(TEXT("/Game/")) || !FPackageName::IsValidLongPackageName(Destination)
        || FPackageName::DoesPackageExist(Destination) || FindPackage(nullptr, *Destination))
        return nullptr;
    // Duplicate the object graph into a new editor package, never the cooked package itself.
    UPackage* Package = CreatePackage(*Destination);
    UDataAsset* Asset = DuplicateObject<UDataAsset>(Source, Package, *FPackageName::GetShortName(Destination));
    if (!Asset) return nullptr;
    Asset->SetFlags(RF_Public | RF_Standalone | RF_Transactional);
    FAssetRegistryModule::AssetCreated(Asset);
    Asset->MarkPackageDirty();
    return Asset;
}

// Text export rounds vectors and physics settings to six decimal places.
static void TransferStruct(FArchive& Archive, FProperty* Property, UObject* Object)
{
    FObjectAndNameAsStringProxyArchive Proxy(Archive, true);
    FStructuredArchiveFromArchive Structured(Proxy);
    Property->SerializeItem(Structured.GetSlot(), Property->ContainerPtrToValuePtr<void>(Object));
}

FString UStockBlueprintLibrary::ReadField(UObject* Object, FName Field)
{
    FProperty* Property = Object ? Object->GetClass()->FindPropertyByName(Field) : nullptr;
    FString Value;
    if (!Property)
    {
        UE_LOG(LogTemp, Error, TEXT("Cannot export stock field %s"), *Field.ToString());
        return Value;
    }
    if (Property->IsA<FStructProperty>())
    {
        TArray<uint8> Bytes;
        FMemoryWriter Writer(Bytes);
        TransferStruct(Writer, Property, Object);
        return FBase64::Encode(Bytes);
    }
    Property->ExportTextItem_InContainer(Value, Object, nullptr, Object, PPF_None);
    return Value;
}

bool UStockBlueprintLibrary::WriteField(UObject* Object, FName Field, const FString& Value)
{
    static const FName AttachParentField(TEXT("AttachParent"));
    FProperty* Property = Object ? Object->GetClass()->FindPropertyByName(Field) : nullptr;
    if (!Property) return false;
    if (Property->IsA<FStructProperty>())
    {
        TArray<uint8> Bytes;
        if (!FBase64::Decode(Value, Bytes)) return false;
        FMemoryReader Reader(Bytes);
        TransferStruct(Reader, Property, Object);
        return !Reader.IsError() && Reader.AtEnd();
    }
    if (Field == AttachParentField && Object->IsA<USceneComponent>())
    {
        USceneComponent* Parent = FindObject<USceneComponent>(Object->GetOuter(), *Value);
        if (!Parent) return false;
        CastChecked<USceneComponent>(Object)->SetupAttachment(Parent);
        return true;
    }
    const TCHAR* End = Property->ImportText_InContainer(*Value, Object, Object, PPF_None);
    return End && !*End;
}

bool UStockBlueprintLibrary::CreateHandler(UBlueprint* Blueprint)
{
    return Blueprint && Blueprint->GetInheritableComponentHandler(true);
}

UActorComponent* UStockBlueprintLibrary::AddTemplate(UBlueprint* Blueprint, UClass* ComponentClass, FName Variable, const FString& Guid, FName NodeName)
{
    USimpleConstructionScript* Script = Blueprint ? Blueprint->SimpleConstructionScript.Get() : nullptr;
    USCS_Node* Root = Script ? Script->GetDefaultSceneRootNode() : nullptr;
    FGuid Id;
    if (!Root || !ComponentClass || !ComponentClass->IsChildOf<USceneComponent>() || !FGuid::Parse(Guid, Id)) return nullptr;
    USCS_Node* Node = Root;
    if (Variable != Root->GetVariableName())
    {
        Node = Script->CreateNode(ComponentClass, Variable);
        Root->AddChildNode(Node);
    }
    if (Node->GetVariableName() != Variable || Node->ComponentClass != ComponentClass) return nullptr;
    Node->VariableGuid = Id;
    if (Node->GetFName() != NodeName && !Node->Rename(*NodeName.ToString(), Script, REN_DontCreateRedirectors)) return nullptr;
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Blueprint);
    return Node->ComponentTemplate;
}

void UStockBlueprintLibrary::AddTableKey(UStringTable* Table, const FString& Key)
{
    Table->GetMutableStringTable()->SetSourceString(FTextKey(*Key), Key, FString());
    Table->MarkPackageDirty();
}
