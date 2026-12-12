// Schema 2: editor-owned property text and complete K2 graphs, not clipboard paste.
#include "BlueprintAssetTextCommandlet.h"
#include "BlueprintPreviewNames.h"
#include "Dom/JsonObject.h"
#include "EdGraphUtilities.h"
#include "EdGraphSchema_K2.h"
#include "K2Node_EditablePinBase.h"
#include "K2Node_AddComponent.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/InheritableComponentHandler.h"
#include "Engine/SimpleConstructionScript.h"
#include "Engine/SCS_Node.h"
#include "Components/SceneComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "WidgetBlueprint.h"
#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetTree.h"
#include "Blueprint/WidgetBlueprintGeneratedClass.h"
#include "Animation/WidgetAnimation.h"
#include "Factories.h"
#include "GameFramework/Actor.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Kismet/BlueprintFunctionLibrary.h"
#include "K2Node_FunctionEntry.h"
#include "Misc/FileHelper.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Misc/DefaultValueHelper.h"
#include "MovieSceneFrameMigration.h"
#include "Serialization/JsonReader.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "UObject/SavePackage.h"
#include "UObject/MetaData.h"
#include "UObject/UnrealType.h"
#include "UObject/UObjectIterator.h"
#include "UObject/UObjectHash.h"
#include "BlueprintCompilationManager.h"
#include "Misc/EngineVersion.h"
#include "Internationalization/Internationalization.h"
#include "Internationalization/Culture.h"
#include "WidgetPreviewResources.h"
#include "BlueprintNestedGraphs.h"
#include "BlueprintTextCallFunction.h"
#include "BlueprintCallArguments.h"

namespace ATNames
{
constexpr TCHAR Value_[] = TEXT(".");
constexpr TCHAR Value_Game_[] = TEXT("/Game/");
constexpr TCHAR ValueAsset_[] = TEXT("Asset=");
constexpr TCHAR ValueBlueprintAssetText[] = TEXT("BlueprintAssetText");
constexpr TCHAR ValueComponentClassOverrides[] = TEXT("ComponentClassOverrides");
constexpr TCHAR ValueComponentTemplates[] = TEXT("ComponentTemplates");
constexpr TCHAR ValueCrcLastCompiledCDO[] = TEXT("CrcLastCompiledCDO");
constexpr TCHAR ValueCrcLastCompiledSignature[] = TEXT("CrcLastCompiledSignature");
constexpr TCHAR ValueDefaultSceneRoot[] = TEXT("DefaultSceneRoot");
constexpr TCHAR ValueDelegateSignatureGraphs[] = TEXT("DelegateSignatureGraphs");
constexpr TCHAR ValueExport[] = TEXT("Export");
constexpr TCHAR ValueExtensions[] = TEXT("Extensions");
constexpr TCHAR ValueFunctionGraphs[] = TEXT("FunctionGraphs");
constexpr TCHAR ValueGeneratedClass[] = TEXT("GeneratedClass");
constexpr TCHAR ValueGeneratedVariables[] = TEXT("GeneratedVariables");
constexpr TCHAR ValueImplementedInterfaces[] = TEXT("ImplementedInterfaces");
constexpr TCHAR ValueImport[] = TEXT("Import");
constexpr TCHAR ValueInheritableComponentHandler[] = TEXT("InheritableComponentHandler");
constexpr TCHAR ValueInput_[] = TEXT("Input=");
constexpr TCHAR ValueLastEditedDocuments[] = TEXT("LastEditedDocuments");
constexpr TCHAR ValueMacroGraphs[] = TEXT("MacroGraphs");
constexpr TCHAR ValueMode_[] = TEXT("Mode=");
constexpr TCHAR ValueNewVariables[] = TEXT("NewVariables");
constexpr TCHAR ValueNodes[] = TEXT("Nodes");
constexpr TCHAR ValueOutput_[] = TEXT("Output=");
constexpr TCHAR ValueParentClass[] = TEXT("ParentClass");
constexpr TCHAR ValueRootComponent[] = TEXT("RootComponent");
constexpr TCHAR ValueSchema[] = TEXT("Schema");
constexpr TCHAR ValueSimpleConstructionScript[] = TEXT("SimpleConstructionScript");
constexpr TCHAR ValueSkeletonGeneratedClass[] = TEXT("SkeletonGeneratedClass");
constexpr TCHAR ValueStatus[] = TEXT("Status");
constexpr TCHAR ValueSubGraphs[] = TEXT("SubGraphs");
constexpr TCHAR ValueThumbnailInfo[] = TEXT("ThumbnailInfo");
constexpr TCHAR ValueTimelines[] = TEXT("Timelines");
constexpr TCHAR ValueUbergraphPages[] = TEXT("UbergraphPages");
constexpr TCHAR ValueVariable[] = TEXT("Variable");
constexpr TCHAR Valueasset[] = TEXT("asset");
constexpr TCHAR ValueobjectName[] = TEXT("objectName");
constexpr TCHAR Valuedefaults[] = TEXT("defaults");
constexpr TCHAR Valueevent[] = TEXT("event");
constexpr TCHAR Valueformat[] = TEXT("format");
constexpr TCHAR Valuefunction[] = TEXT("function");
constexpr TCHAR Valuegraphs[] = TEXT("graphs");
constexpr TCHAR Valuekind[] = TEXT("kind");
constexpr TCHAR Valuename[] = TEXT("name");
constexpr TCHAR Valuenative_asset[] = TEXT("native-asset");
constexpr TCHAR ValuenodeCount[] = TEXT("nodeCount");
constexpr TCHAR Valueparent[] = TEXT("parent");
constexpr TCHAR Valueproperties[] = TEXT("properties");
constexpr TCHAR Valueschema[] = TEXT("schema");
constexpr TCHAR Valuetext[] = TEXT("text");
constexpr TCHAR Valuevariables[] = TEXT("variables");
}

namespace AssetText
{
using Json = TSharedRef<FJsonObject>;
using Values = TArray<TSharedPtr<FJsonValue>>;
constexpr TCHAR Dependencies[] = TEXT("dependencies");
constexpr TCHAR AssetMetadata[] = TEXT("assetMetadata");
constexpr TCHAR RootState[] = TEXT("root");
constexpr TCHAR RootNodeState[] = TEXT("node");
constexpr TCHAR RootTemplateState[] = TEXT("template");
constexpr TCHAR Interfaces[] = TEXT("interfaces");
constexpr TCHAR InterfaceKind[] = TEXT("interface");
constexpr TCHAR WidgetState[] = TEXT("widget");
constexpr TCHAR WidgetRoot[] = TEXT("tree");
constexpr TCHAR WidgetTreeProperty[] = TEXT("WidgetTree");
constexpr TCHAR WidgetAnimationsProperty[] = TEXT("Animations");
constexpr TCHAR WidgetAnimations[] = TEXT("animations");
const TSet<FName> RootOwned = {TEXT("ComponentTemplate"),TEXT("ChildNodes")};

// Graph/variable ownership is explicit; compiler products and editor session state
// are regenerated. Other non-transient Blueprint properties are carried as text.
const TSet<FName> BlueprintOwned = {
    ATNames::ValueParentClass, ATNames::ValueGeneratedClass, ATNames::ValueSkeletonGeneratedClass,
    ATNames::ValueNewVariables, ATNames::ValueUbergraphPages, ATNames::ValueFunctionGraphs,
    ATNames::ValueMacroGraphs, ATNames::ValueDelegateSignatureGraphs, ATNames::ValueSimpleConstructionScript,
    ATNames::ValueComponentTemplates, ATNames::ValueTimelines, ATNames::ValueInheritableComponentHandler,
    ATNames::ValueGeneratedVariables, ATNames::ValueImplementedInterfaces, ATNames::ValueComponentClassOverrides,
    ATNames::ValueExtensions, ATNames::ValueLastEditedDocuments, ATNames::ValueThumbnailInfo,
    ATNames::ValueStatus, ATNames::ValueCrcLastCompiledCDO, ATNames::ValueCrcLastCompiledSignature, WidgetTreeProperty, WidgetAnimationsProperty};
const TSet<FName> GraphOwned = {ATNames::ValueNodes, ATNames::ValueSubGraphs, ATNames::ValueSchema};
const TSet<FName> DefaultOwned = {ATNames::ValueRootComponent, ATNames::ValueDefaultSceneRoot};
const TSet<FName> ObjectDefaultOwned;
// Start with ordinary direct UObject Blueprints. Other native UObject families
// can have additional owned state and are not implicitly supported by this path.
bool IsPlainObject(const UClass* Parent) { return Parent==UObject::StaticClass(); }
bool IsComponent(const UClass* Parent) { return Parent && Parent->IsChildOf(UActorComponent::StaticClass()); }
bool IsFunctionLibrary(const UBlueprint* BP)
{
    return BP && BP->ParentClass==UBlueprintFunctionLibrary::StaticClass() && BP->BlueprintType==BPTYPE_FunctionLibrary;
}
const TSet<FName>& DefaultExclusions(const UBlueprint* BP)
{
    return (IsPlainObject(BP->ParentClass) || IsComponent(BP->ParentClass) || IsFunctionLibrary(BP)) ? ObjectDefaultOwned : DefaultOwned;
}
constexpr TCHAR LabelsMode[] = TEXT("Labels");

bool Read(const FString& Path, TSharedPtr<FJsonObject>& Value)
{
    FString Text;
    return FFileHelper::LoadFileToString(Text,*Path) && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Text),Value) && Value.IsValid();
}
bool Write(const FString& Path, Json Value)
{
    FString Text;
    auto Writer=TJsonWriterFactory<TCHAR,TPrettyJsonPrintPolicy<TCHAR>>::Create(&Text);
    return FJsonSerializer::Serialize(Value,Writer) && FFileHelper::SaveStringToFile(Text,*Path,FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
}
bool ExportLabels(const FString& Path)
{
    // UI metadata only: no Blueprint construction or asset serialization.
    FInternationalization::Get().SetCurrentCulture(TEXT("en"));
    auto Functions=MakeShared<FJsonObject>();
    auto Parents=MakeShared<FJsonObject>();
    for(TObjectIterator<UClass> It;It;++It)
    {
        UClass* Class=*It;
        const FString Owner=Class->GetPathName();
        if(!Class->HasAnyClassFlags(CLASS_Native) || !Owner.StartsWith(TEXT("/Script/Engine.")))continue;
        if(Class->GetSuperClass())Parents->SetStringField(Owner,Class->GetSuperClass()->GetPathName());
        for(TFieldIterator<UFunction> Function(Class,EFieldIteratorFlags::ExcludeSuper);Function;++Function)
        {
            UFunction* F=*Function;
            if(!F->HasAnyFunctionFlags(FUNC_BlueprintCallable|FUNC_BlueprintPure|FUNC_BlueprintEvent))continue;
            auto Entry=MakeShared<FJsonObject>();
            Entry->SetStringField(TEXT("title"),F->GetDisplayNameText().ToString());
            const FString Compact=F->GetMetaData(TEXT("CompactNodeTitle"));
            if(!Compact.IsEmpty())Entry->SetStringField(TEXT("compactTitle"),Compact);
            Functions->SetObjectField(Owner+TEXT("::")+F->GetName(),Entry);
        }
    }
    auto Root=MakeShared<FJsonObject>();
    Root->SetNumberField(ATNames::Valueschema,1);
    Root->SetStringField(TEXT("engineVersion"),FEngineVersion::Current().ToString());
    Root->SetStringField(TEXT("culture"),FInternationalization::Get().GetCurrentCulture()->GetName());
    Root->SetStringField(TEXT("coverage"),TEXT("Loaded native /Script/Engine classes: Blueprint callable, pure and event functions. Engine metadata only; no game or mod classes."));
    Root->SetObjectField(TEXT("functions"),Functions);
    Root->SetObjectField(TEXT("parents"),Parents);
    return Functions->Values.Num()>0 && Write(Path,Root);
}
bool Keys(const FJsonObject& Value, std::initializer_list<const TCHAR*> Allowed)
{
    TSet<FString> Names; for(const TCHAR* Name:Allowed)Names.Add(Name);
    for(const TPair<FString,TSharedPtr<FJsonValue>>& Pair:Value.Values)if(!Names.Contains(Pair.Key))
    { UE_LOG(LogTemp,Error,TEXT("Unknown asset-text field %s"),*Pair.Key);return false; }
    return true;
}
Json Properties(const UObject* Object, const UObject* Baseline, const TSet<FName>& Excluded, bool IncludeTransient=false, bool IncludeDuplicateTransient=false)
{
    auto Result=MakeShared<FJsonObject>();
    for(TFieldIterator<FProperty> It(Object->GetClass());It;++It)
    {
        const FProperty* P=*It;
        if(Excluded.Contains(P->GetFName()) || P->HasAnyPropertyFlags(CPF_Deprecated) ||
           (!IncludeTransient && P->HasAnyPropertyFlags(CPF_Transient)) ||
           (!IncludeDuplicateTransient && P->HasAnyPropertyFlags(CPF_DuplicateTransient)))continue;
        if(Baseline && P->GetOwnerClass()->IsChildOf(Baseline->GetClass()) && P->GetOwnerClass()!=Baseline->GetClass())continue;
        if(Baseline && P->Identical_InContainer(Object,Baseline))continue;
        FString Text;
        P->ExportTextItem_Direct(Text,P->ContainerPtrToValuePtr<void>(Object),P->ContainerPtrToValuePtr<void>(Object),const_cast<UObject*>(Object),PPF_None);
        Result->SetStringField(P->GetName(),Text);
    }
    return Result;
}
bool Apply(UObject* Object, const FJsonObject& Map, const TSet<FName>& Excluded)
{
    static const FName StaticMeshField(TEXT("StaticMesh"));
    for(const TPair<FString,TSharedPtr<FJsonValue>>& Pair:Map.Values)
    {
        FProperty* P=FindFProperty<FProperty>(Object->GetClass(),*Pair.Key);
        FString Text;
        if(!P || Excluded.Contains(P->GetFName()) || !Pair.Value->TryGetString(Text))
        { UE_LOG(LogTemp,Error,TEXT("Unsupported property %s"),*Pair.Key);return false; }
        if(const auto* Struct=CastField<FStructProperty>(P);Struct && Struct->Struct==FMovieSceneFrameRange::StaticStruct())
        {
            // UE's native range importer does not advance Buffer. Parse its exact
            // exported representation here instead of relaxing full-text validation.
            TArray<FString> Fields;Text.ParseIntoArray(Fields,TEXT(":"),false);
            if(Fields.Num()!=4)return false;
            TRangeBound<FFrameNumber> Bounds[2];
            for(int32 I=0;I<2;++I)
            {
                int32 Frame;
                if(!FDefaultValueHelper::ParseInt(Fields[I*2+1],Frame))return false;
                const FString& Kind=Fields[I*2];
                if(Kind==TEXT("Open"))Bounds[I]=TRangeBound<FFrameNumber>::Open();
                else if(Kind==TEXT("Inclusive"))Bounds[I]=TRangeBound<FFrameNumber>::Inclusive(FFrameNumber(Frame));
                else if(Kind==TEXT("Exclusive"))Bounds[I]=TRangeBound<FFrameNumber>::Exclusive(FFrameNumber(Frame));
                else return false;
            }
            P->ContainerPtrToValuePtr<FMovieSceneFrameRange>(Object)->Value=TRange<FFrameNumber>(Bounds[0],Bounds[1]);
            continue;
        }
        if(auto* Component=Cast<UStaticMeshComponent>(Object);Component && P->GetFName()==StaticMeshField)
        {
            // A direct write leaves KnownStaticMesh pointing at the inherited mesh.
            TObjectPtr<UStaticMesh> Mesh=nullptr;
            const TCHAR* End=P->ImportText_Direct(*Text,&Mesh,Object,PPF_None,GWarn);
            if(!End || *End || (!Mesh && Text!=TEXT("None")) ||
               (Component->GetStaticMesh()!=Mesh.Get() && !Component->SetStaticMesh(Mesh.Get())))
            { UE_LOG(LogTemp,Error,TEXT("Cannot import StaticMesh on %s"),*Object->GetPathName());return false; }
            continue;
        }
        const TCHAR* End=P->ImportText_Direct(*Text,P->ContainerPtrToValuePtr<void>(Object),Object,PPF_None,GWarn);
        if(!End || *End!=0){UE_LOG(LogTemp,Error,TEXT("Cannot import property %s"),*Pair.Key);return false;}
    }
    return true;
}
// Component object identities are relative to their owning package. All objects
// are allocated before importing properties so cross-references can resolve.
constexpr TCHAR Components[] = TEXT("components");
constexpr TCHAR Objects[] = TEXT("objects");
constexpr TCHAR ObjectId[] = TEXT("id");
constexpr TCHAR ObjectClass[] = TEXT("class");
constexpr TCHAR ObjectOuter[] = TEXT("outer");
constexpr TCHAR ObjectFlags[] = TEXT("flags");
constexpr TCHAR ScriptRoot[] = TEXT("scs");
constexpr TCHAR GeneratedTemplates[] = TEXT("generatedTemplates");
constexpr TCHAR Templates[] = TEXT("templates");
constexpr TCHAR BlueprintOwner[] = TEXT("$blueprint");
constexpr TCHAR ClassOwner[] = TEXT("$class");
constexpr EObjectFlags StoredFlags = EObjectFlags(RF_Public|RF_Transactional|RF_ArchetypeObject|RF_DefaultSubObject);
FString ObjectKey(const UObject* Object,const UBlueprint* BP)
{
    if(Object==BP)return BlueprintOwner;
    if(Object==BP->GeneratedClass)return ClassOwner;
    return Object->GetPathName(BP->GetOutermost());
}
bool LegacyRoot(const UBlueprint* BP)
{
    const auto& Nodes=BP->SimpleConstructionScript->GetAllNodes();
    return BP->ParentClass==AActor::StaticClass() && !BP->ComponentTemplates.Num() &&
        !CastChecked<UBlueprintGeneratedClass>(BP->GeneratedClass)->ComponentTemplates.Num() && Nodes.Num()==1 &&
        Nodes[0]->GetVariableName()==ATNames::ValueDefaultSceneRoot && Nodes[0]->ComponentClass==USceneComponent::StaticClass();
}
Values ExportObjectTree(const UBlueprint* BP,const TArray<UObject*>& Roots)
{
    TSet<UObject*> Owned;
    TFunction<void(UObject*)> Collect=[&](UObject* Object)
    {
        if(!Object || Owned.Contains(Object) || Object->HasAnyFlags(RF_Transient))return;
        Owned.Add(Object);
        TArray<UObject*> Children;GetObjectsWithOuter(Object,Children,EGetObjectsFlags::None);
        for(UObject* Child:Children)Collect(Child);
    };
    for(UObject* Object:Roots)Collect(Object);
    // The hidden default-root node can own a template outside the SCS itself.
    TArray<UObject*> Initial=Owned.Array();
    for(UObject* Object:Initial)if(auto* Node=Cast<USCS_Node>(Object))Collect(Node->ComponentTemplate);
    TArray<UObject*> Sorted=Owned.Array();Sorted.Sort([&](const UObject& A,const UObject& B){return ObjectKey(&A,BP)<ObjectKey(&B,BP);});
    Values Rows;
    for(UObject* Object:Sorted)
    {
        auto Row=MakeShared<FJsonObject>();
        Row->SetStringField(ObjectId,ObjectKey(Object,BP));
        Row->SetStringField(ATNames::Valuename,Object->GetName());
        Row->SetStringField(ObjectClass,Object->GetClass()->GetPathName());
        Row->SetStringField(ObjectOuter,ObjectKey(Object->GetOuter(),BP));
        Row->SetNumberField(ObjectFlags,uint32(Object->GetFlags()&StoredFlags));
        Row->SetObjectField(ATNames::Valueproperties,Properties(Object,Object->GetClass()->GetDefaultObject(),{},false,true));
        Rows.Add(MakeShared<FJsonValueObject>(Row));
    }
    return Rows;
}
Json ExportComponents(const UBlueprint* BP)
{
    TArray<UObject*> Roots={BP->SimpleConstructionScript};
    for(const USCS_Node* Node:BP->SimpleConstructionScript->GetAllNodes())Roots.Add(Node->ComponentTemplate);
    for(UActorComponent* Template:BP->ComponentTemplates)Roots.Add(Template);
    for(UActorComponent* Template:CastChecked<UBlueprintGeneratedClass>(BP->GeneratedClass)->ComponentTemplates)Roots.Add(Template);
    auto Data=MakeShared<FJsonObject>();Data->SetArrayField(Objects,ExportObjectTree(BP,Roots));
    Data->SetStringField(ScriptRoot,ObjectKey(BP->SimpleConstructionScript,BP));
    Values References;for(UActorComponent* Template:BP->ComponentTemplates)References.Add(MakeShared<FJsonValueString>(ObjectKey(Template,BP)));
    Data->SetArrayField(Templates,References);
    References.Empty();
    for(UActorComponent* Template:CastChecked<UBlueprintGeneratedClass>(BP->GeneratedClass)->ComponentTemplates)References.Add(MakeShared<FJsonValueString>(ObjectKey(Template,BP)));
    Data->SetArrayField(GeneratedTemplates,References);return Data;
}
bool ImportObjectTree(UBlueprint* BP,const Values& Rows,TMap<FString,UObject*>& Allocated,const TSet<UClass*>& PendingClasses)
{
    Allocated.Add(BlueprintOwner,BP);Allocated.Add(ClassOwner,BP->GeneratedClass);
    TMap<FString,TSharedPtr<FJsonObject>> Pending;
    for(const auto& Value:Rows)
    {
        auto Row=Value->AsObject();
        if(!Row || !Keys(*Row,{ObjectId,ATNames::Valuename,ObjectClass,ObjectOuter,ObjectFlags,ATNames::Valueproperties}))return false;
        const FString Id=Row->GetStringField(ObjectId);
        if(Allocated.Contains(Id) || Pending.Contains(Id))return false;
        Pending.Add(Id,Row);
    }
    while(Pending.Num())
    {
        bool Progress=false;
        for(auto It=Pending.CreateIterator();It;++It)
        {
            const auto& Row=It.Value();UObject** Outer=Allocated.Find(Row->GetStringField(ObjectOuter));
            if(!Outer)continue;
            UClass* Class=LoadObject<UClass>(nullptr,*Row->GetStringField(ObjectClass));
            const FString Name=Row->GetStringField(ATNames::Valuename);
            if(!Class || Name.IsEmpty() || Class->IsChildOf(UClass::StaticClass()))return false;
            const uint32 Flags=uint32(Row->GetIntegerField(ObjectFlags));
            if(Flags&~uint32(StoredFlags)){UE_LOG(LogTemp,Error,TEXT("Unsupported component object flags."));return false;}
            UObject* Object=FindObject<UObject>(*Outer,*Name);
            if(Object && Object->GetClass()!=Class)return false;
            if(!Object)Object=NewObject<UObject>(*Outer,Class,*Name,EObjectFlags(Flags));
            if(!Object || ObjectKey(Object,BP)!=It.Key())return false;
            Allocated.Add(It.Key(),Object);It.RemoveCurrent();Progress=true;
        }
        if(!Progress){UE_LOG(LogTemp,Error,TEXT("Unresolved component object owners."));return false;}
    }
    for(const auto& Value:Rows)
    {
        auto Row=Value->AsObject();
        UObject* Object=Allocated.FindChecked(Row->GetStringField(ObjectId));
        // Peer Blueprint member fields do not exist yet. Validate and restore
        // their explicit values in RestoreBatchObjectDefaults after compilation.
        if(PendingClasses.Contains(Object->GetClass()))continue;
        if(!Apply(Object,*Row->GetObjectField(ATNames::Valueproperties),{}))return false;
    }
    return true;
}
bool ImportComponents(UBlueprint* BP,const FJsonObject& Data,const TSet<UClass*>& PendingClasses)
{
    if(!Keys(Data,{Objects,ScriptRoot,Templates,GeneratedTemplates}))return false;
    // Remove only the factory's disposable automatic root before allocating source identities.
    for(USCS_Node* Node:BP->SimpleConstructionScript->GetAllNodes())
        if(Node->ComponentTemplate)Node->ComponentTemplate->Rename(nullptr,GetTransientPackage(),REN_DontCreateRedirectors);
    BP->SimpleConstructionScript->Rename(nullptr,GetTransientPackage(),REN_DontCreateRedirectors);
    BP->SimpleConstructionScript=nullptr;BP->ComponentTemplates.Empty();
    TMap<FString,UObject*> Allocated;
    if(!ImportObjectTree(BP,Data.GetArrayField(Objects),Allocated,PendingClasses))return false;
    BP->SimpleConstructionScript=Cast<USimpleConstructionScript>(Allocated.FindRef(Data.GetStringField(ScriptRoot)));
    if(!BP->SimpleConstructionScript)return false;
    for(const auto& Value:Data.GetArrayField(Templates))
    {
        auto* Template=Cast<UActorComponent>(Allocated.FindRef(Value->AsString()));
        if(!Template)return false;BP->ComponentTemplates.Add(Template);
    }
    for(const auto& Value:Data.GetArrayField(GeneratedTemplates))
    {
        auto* Template=Cast<UActorComponent>(Allocated.FindRef(Value->AsString()));
        if(!Template)return false;BP->ComponentTemplates.AddUnique(Template);
    }
    return true;
}
bool ValidateComponentTemplateOwners(UBlueprint* BP)
{
    // UBlueprint::PostLoad rebuilds this array from stock AddComponent nodes.
    // A generic function call can execute today but lose its template on recompile.
    TArray<UK2Node_AddComponent*> Nodes;
    FBlueprintEditorUtils::GetAllNodesOfClass(BP,Nodes);
    TSet<UActorComponent*> Referenced;
    for(const UK2Node_AddComponent* Node:Nodes)Referenced.Add(Node->GetTemplateFromNode());
    for(UActorComponent* Template:BP->ComponentTemplates)if(!Referenced.Contains(Template))
    {
        UE_LOG(LogTemp,Error,TEXT("Component template %s requires a stock K2Node_AddComponent owner; a generic AddComponent call does not survive ordinary editor recompile."),*Template->GetName());
        return false;
    }
    return true;
}
#include "BlueprintNativeDefaults.h"
#include "BlueprintComponentClassOverrides.h"
FString UnsupportedReason(const UBlueprint* BP)
{
    const auto* Widget=Cast<UWidgetBlueprint>(BP);
    if(!BP || !BP->ParentClass ||
       !(IsFunctionLibrary(BP) || (BP->BlueprintType==BPTYPE_Normal &&
         (Widget?BP->ParentClass->IsChildOf(UUserWidget::StaticClass()):(BP->ParentClass->IsChildOf(AActor::StaticClass()) || IsComponent(BP->ParentClass) || IsPlainObject(BP->ParentClass))))) ||
       BP->MacroGraphs.Num() || BP->DelegateSignatureGraphs.Num() || BP->Timelines.Num() ||
       BP->GetExtensions().Num() || (!Widget && BP->GeneratedVariables.Num()) ||
       (BP->InheritableComponentHandler && !BP->InheritableComponentHandler->IsEmpty()))
    {
        return FString::Printf(TEXT("Unsupported Blueprint state: %s parent=%s type=%d macros=%d delegates=%d timelines=%d overrides=%d extensions=%d generatedVariables=%d inheritedOverrides=%d"),
            *GetNameSafe(BP),BP?*GetPathNameSafe(BP->ParentClass):TEXT("None"),BP?int32(BP->BlueprintType):-1,
            BP?BP->MacroGraphs.Num():0,BP?BP->DelegateSignatureGraphs.Num():0,BP?BP->Timelines.Num():0,
            BP?BP->ComponentClassOverrides.Num():0,BP?BP->GetExtensions().Num():0,BP?BP->GeneratedVariables.Num():0,BP&&BP->InheritableComponentHandler?1:0);
    }
    if(Widget && !Widget->WidgetTree)
        return TEXT("Widget export requires a WidgetTree.");
    if(IsFunctionLibrary(BP))
    {
        if(BP->NewVariables.Num() || BP->UbergraphPages.Num() || BP->ImplementedInterfaces.Num())
            return TEXT("Function library must contain functions only, without member variables, event graphs or interfaces.");
        for(const UEdGraph* Graph:BP->FunctionGraphs)
        {
            const UK2Node_FunctionEntry* Entry=nullptr;
            for(const UEdGraphNode* Node:Graph->Nodes)if(auto* Candidate=Cast<UK2Node_FunctionEntry>(Node))
            {if(Entry)return TEXT("Function library requires one entry per function.");Entry=Candidate;}
            if(!Entry || (Entry->GetExtraFlags() & (FUNC_Static|FUNC_BlueprintPure))!=(FUNC_Static|FUNC_BlueprintPure))
                return TEXT("Function library currently supports pure static functions only.");
        }
    }
    if(IsPlainObject(BP->ParentClass) || IsComponent(BP->ParentClass) || IsFunctionLibrary(BP))
    {
        const auto* Generated=Cast<UBlueprintGeneratedClass>(BP->GeneratedClass);
        if(BP->SimpleConstructionScript || BP->ComponentTemplates.Num() || (Generated && Generated->ComponentTemplates.Num()))
            return TEXT("Object, component and function-library Blueprints cannot contain actor construction state.");
    }
    else if(!Widget && !BP->SimpleConstructionScript)return TEXT("Blueprint export requires a SimpleConstructionScript.");
    return BlueprintNestedGraphs::Validate(BP);
}
bool Supported(const UBlueprint* BP)
{
    const FString Reason=UnsupportedReason(BP);
    if(!Reason.IsEmpty()){UE_LOG(LogTemp,Error,TEXT("%s"),*Reason);return false;}
    return true;
}
bool CheckCallArguments(UBlueprint* BP)
{
    TArray<UEdGraph*> Graphs;BP->GetAllGraphs(Graphs);
    for(UEdGraph* Graph:Graphs)for(UEdGraphNode* Node:Graph->Nodes)
        if(auto* Call=Cast<UBlueprintTextCallFunction>(Node))
        {
            FString Error;
            if(!Call->CheckArguments(Error))
            {UE_LOG(LogTemp,Error,TEXT("%s.%s: %s"),*Graph->GetName(),*Call->GetName(),*Error);return false;}
        }
    return true;
}
// The editor tag API addresses the asset object in package metadata, not its
// class, CDO, subobjects or the package's own metadata.
void ExportAssetMetadata(UObject* Asset, Json Root)
{
    const auto* Tags=FMetaData::GetMapForObject(Asset);
    if(!Tags)return;
    auto ValuesByName=MakeShared<FJsonObject>();
    for(const auto& Tag:*Tags)
    {
        if(Asset->IsA<UBlueprint>() && Tag.Key==BlueprintPreviewNames::RoleMetadata)continue;
        ValuesByName->SetStringField(Tag.Key.ToString(),Tag.Value);
    }
    if(!ValuesByName->Values.IsEmpty())Root->SetObjectField(AssetMetadata,ValuesByName);
}
bool RestoreAssetMetadata(UBlueprint* BP,const FJsonObject& Root)
{
    if(!Root.HasField(AssetMetadata))return true;
    if(!Root.HasTypedField<EJson::Object>(AssetMetadata))return false;
    TSet<FName> Seen={BlueprintPreviewNames::RoleMetadata};
    for(const auto& Tag:Root.GetObjectField(AssetMetadata)->Values)
    {
        if(Tag.Key.IsEmpty() || Tag.Key.Len()>=NAME_SIZE || Tag.Value->Type!=EJson::String)return false;
        const FName Key(*Tag.Key);
        if(Seen.Contains(Key))return false;
        Seen.Add(Key);
        BP->GetPackage()->GetMetaData().SetValue(BP,Key,*Tag.Value->AsString());
    }
    return true;
}
bool Export(const FString& Asset, const FString& Path, const FString& PreviewResources=FString())
{
    UPackage* Package=LoadPackage(nullptr,*Asset,LOAD_None);
    UBlueprint* BP=nullptr;
    if(Package)
    {
        TArray<UObject*> ObjectsInPackage;GetObjectsWithOuter(Package,ObjectsInPackage,EGetObjectsFlags::None);
        for(UObject* Object:ObjectsInPackage)
            if(auto* Candidate=Cast<UBlueprint>(Object))
            {
                if(BP){UE_LOG(LogTemp,Error,TEXT("Multiple Blueprints in package are unsupported: %s"),*Asset);return false;}
                BP=Candidate;
            }
    }
    if(!BP){UE_LOG(LogTemp,Error,TEXT("No Blueprint found in package: %s"),*Asset);return false;}
    if(!Supported(BP) || !BP->GeneratedClass)return false;
    auto Root=MakeShared<FJsonObject>();
    Root->SetNumberField(ATNames::Valueschema,2);Root->SetStringField(ATNames::Valueformat,ATNames::Valuenative_asset);
    Root->SetStringField(ATNames::Valueasset,Asset);Root->SetStringField(ATNames::Valueparent,BP->ParentClass->GetPathName());
    if(!ExportComponentClassOverrides(BP,Root))return false;
    const FString Role=BP->GetOutermost()->GetMetaData().GetValue(BP,BlueprintPreviewNames::RoleMetadata);
    if(!Role.IsEmpty())Root->SetStringField(BlueprintPreviewNames::EditorRole,Role);
    ExportAssetMetadata(BP,Root);
    if(BP->GetName()!=FPackageName::GetLongPackageAssetName(Asset))
        Root->SetStringField(ATNames::ValueobjectName,BP->GetName());
    Root->SetObjectField(ATNames::Valueproperties,Properties(BP,BP->GetClass()->GetDefaultObject(),BlueprintOwned));
    if(const auto* Widget=Cast<UWidgetBlueprint>(BP))
    {
        auto Data=MakeShared<FJsonObject>();
        Data->SetStringField(WidgetRoot,ObjectKey(Widget->WidgetTree,BP));
        TArray<UObject*> Roots={Widget->WidgetTree};
        Values Animations;
        for(UWidgetAnimation* Animation:Widget->Animations)
        {
            Roots.Add(Animation);Animations.Add(MakeShared<FJsonValueString>(ObjectKey(Animation,BP)));
        }
        if(Animations.Num())Data->SetArrayField(WidgetAnimations,Animations);
        Data->SetArrayField(Objects,ExportObjectTree(BP,Roots));
        Root->SetObjectField(WidgetState,Data);
    }
    else if(IsPlainObject(BP->ParentClass) || IsComponent(BP->ParentClass) || IsFunctionLibrary(BP))
    {
        // These Blueprint families have no actor construction tree. Their
        // variables, defaults, native subobjects and graphs are exported below.
    }
    else if(LegacyRoot(BP))
    {
    const USCS_Node* RootNode=BP->SimpleConstructionScript->GetAllNodes()[0];
    auto RootData=MakeShared<FJsonObject>();
    RootData->SetObjectField(RootNodeState,Properties(RootNode,RootNode->GetClass()->GetDefaultObject(),RootOwned));
    RootData->SetObjectField(RootTemplateState,Properties(RootNode->ComponentTemplate,RootNode->ComponentClass->GetDefaultObject(),{}));
    Root->SetObjectField(RootState,RootData);
    }
    else Root->SetObjectField(Components,ExportComponents(BP));
    Values Variables;
    for(const FBPVariableDescription& Var:BP->NewVariables)
    {
        FString Text;FBPVariableDescription::StaticStruct()->ExportText(Text,&Var,nullptr,BP,PPF_None,nullptr);
        Variables.Add(MakeShared<FJsonValueString>(Text));
    }
    Root->SetArrayField(ATNames::Valuevariables,Variables);
    // Compare inherited fields against the parent CDO; export every authored variable,
    // including transient initial values, separately from inherited defaults.
    UObject* CDO=BP->GeneratedClass->GetDefaultObject();
    auto Defaults=Properties(CDO,BP->ParentClass->GetDefaultObject(),DefaultExclusions(BP));
    for(const auto& Var:BP->NewVariables)
    {
        const FProperty* P=FindFProperty<FProperty>(BP->GeneratedClass,Var.VarName);
        if(!P)return false;
        FString Text;P->ExportTextItem_Direct(Text,P->ContainerPtrToValuePtr<void>(CDO),P->ContainerPtrToValuePtr<void>(CDO),CDO,PPF_None);
        Defaults->SetStringField(Var.VarName.ToString(),Text);
    }
    Root->SetObjectField(ATNames::Valuedefaults,Defaults);
    auto NativeState=MakeShared<FJsonObject>();if(!ExportNativeDefaults(BP,NativeState))return false;
    const FString ParentPath=BP->ParentClass->GetPathName();
    if(NativeState->GetArrayField(Objects).Num() ||
       (ParentPath!=TEXT("/Script/Engine.Actor") && ParentPath!=TEXT("/Script/CoreUObject.Object") && ParentPath!=TEXT("/Script/Engine.BlueprintFunctionLibrary") && ParentPath!=TEXT("/Script/UMG.UserWidget")))
        Root->SetObjectField(NativeDefaults,NativeState);
    Values Graphs;
    TSet<FString> DependencyPaths;
    TArray<UEdGraph*> AllGraphs;BP->GetAllGraphs(AllGraphs);
    TArray<UObject*> GraphObjects;
    bool Nested=false;
    for(UEdGraph* Graph:AllGraphs){GraphObjects.Add(Graph);Nested|=Graph->SubGraphs.Num()>0;}
    TFunction<void(UEdGraph*,const TCHAR*)> ExportGraph=[&](UEdGraph* Graph,const TCHAR* Kind)
    {
        auto G=MakeShared<FJsonObject>();G->SetStringField(ATNames::Valuename,Graph->GetName());G->SetStringField(ATNames::Valuekind,Kind);
        G->SetObjectField(ATNames::Valueproperties,Properties(Graph,Graph->GetClass()->GetDefaultObject(),GraphOwned));
        if(auto* Composite=Cast<UK2Node_Composite>(Graph->GetOuter()))
        {
            auto Owner=MakeShared<FJsonObject>();
            Owner->SetStringField(BlueprintNestedGraphs::GraphKey,Composite->GetGraph()->GraphGuid.ToString(EGuidFormats::Digits));
            Owner->SetStringField(BlueprintNestedGraphs::NodeKey,Composite->GetName());
            Owner->SetStringField(BlueprintNestedGraphs::EntryKey,Composite->InputSinkNode->GetName());
            Owner->SetStringField(BlueprintNestedGraphs::ExitKey,Composite->OutputSourceNode->GetName());
            G->SetObjectField(BlueprintNestedGraphs::Owner,Owner);
        }
        TSet<UObject*> Selection;
        auto Calls=MakeShared<FJsonObject>();
        for(UEdGraphNode* Node:Graph->Nodes)
        {
            // Match the engine's save-time normalization of user-pin metadata.
            if(auto* Editable=Cast<UK2Node_EditablePinBase>(Node))Editable->UpdateUserDefinedPinDefaultValues();
            Selection.Add(Node);
            if(auto* Call=Cast<UK2Node_CallFunction>(Node))
                if(Call->GetClass()==UK2Node_CallFunction::StaticClass() || Call->IsA<UBlueprintTextCallFunction>())
                    Calls->SetObjectField(Call->GetName(),BlueprintCallArguments::Snapshot(Call));
            for(const UEdGraphPin* Pin:Node->Pins)
                if(Pin->DefaultObject && Pin->DefaultObject->GetOutermost()!=BP->GetOutermost())
                    DependencyPaths.Add(Pin->DefaultObject->GetPathName());
        }
        FString Text;
        if(Nested)Text=BlueprintNestedGraphs::ExportNodes(Graph,GraphObjects);
        else FEdGraphUtilities::ExportNodesToText(Selection,Text);
        G->SetStringField(ATNames::Valuetext,Text);G->SetNumberField(ATNames::ValuenodeCount,Graph->Nodes.Num());
        if(Calls->Values.Num())G->SetObjectField(BlueprintCallArguments::Requests,Calls);
        Graphs.Add(MakeShared<FJsonValueObject>(G));
        for(UEdGraph* Child:Graph->SubGraphs)ExportGraph(Child,BlueprintNestedGraphs::Kind);
    };
    for(UEdGraph* Graph:BP->UbergraphPages)ExportGraph(Graph,ATNames::Valueevent);
    for(UEdGraph* Graph:BP->FunctionGraphs)ExportGraph(Graph,ATNames::Valuefunction);
    if(BP->ImplementedInterfaces.Num())
    {
        Values Descriptions;
        for(const auto& Description:BP->ImplementedInterfaces)
        {
            auto Item=MakeShared<FJsonObject>();Item->SetStringField(ObjectClass,Description.Interface->GetPathName());
            Values Names;
            for(UEdGraph* Graph:Description.Graphs)
            {
                ExportGraph(Graph,InterfaceKind);
                Names.Add(MakeShared<FJsonValueString>(Graph->GetName()));
            }
            Item->SetArrayField(ATNames::Valuegraphs,Names);Descriptions.Add(MakeShared<FJsonValueObject>(Item));
        }
        Root->SetArrayField(Interfaces,Descriptions);
    }
    Root->SetArrayField(ATNames::Valuegraphs,Graphs);
    TArray<FString> SortedDependencies=DependencyPaths.Array();SortedDependencies.Sort();
    Values DependencyValues;for(const FString& Dependency:SortedDependencies)DependencyValues.Add(MakeShared<FJsonValueString>(Dependency));
    Root->SetArrayField(Dependencies,DependencyValues);
    return Write(Path,Root) && (PreviewResources.IsEmpty() || WidgetPreviewResources::Export(BP,PreviewResources));
}
struct GraphFactory final : FCustomizableTextObjectFactory
{
    TSet<UEdGraphNode*> Nodes;
    bool Rejected=false;
    GraphFactory():FCustomizableTextObjectFactory(GWarn){}
    bool CanCreateClass(UClass* Class,bool& Omit)const override
    { Omit=true;return Class->IsChildOf(UEdGraphNode::StaticClass()); }
    void ProcessConstructedObject(UObject* Object)override
    {
        UEdGraphNode* Node=CastChecked<UEdGraphNode>(Object);
        Node->GetGraph()->Nodes.Add(Node);Nodes.Add(Node);
    }
};
UBlueprint* CreateImport(const FJsonObject& Root)
{
    if(!Keys(Root,{ATNames::Valueschema,ATNames::Valueformat,ATNames::Valueasset,ATNames::ValueobjectName,ATNames::Valueparent,ATNames::Valueproperties,ATNames::Valuevariables,ATNames::Valuedefaults,ATNames::Valuegraphs,Dependencies,RootState,Components,Interfaces,WidgetState,NativeDefaults,ComponentClassOverrides,BlueprintPreviewNames::EditorRole,AssetMetadata}) ||
       Root.GetIntegerField(ATNames::Valueschema)!=2 || Root.GetStringField(ATNames::Valueformat)!=ATNames::Valuenative_asset)return nullptr;
    const FString Asset=Root.GetStringField(ATNames::Valueasset);
    if(!Asset.StartsWith(ATNames::Value_Game_) || !FPackageName::IsValidLongPackageName(Asset))return nullptr;
    FString ObjectName=FPackageName::GetLongPackageAssetName(Asset);
    if(Root.HasField(ATNames::ValueobjectName) && !Root.TryGetStringField(ATNames::ValueobjectName,ObjectName))return nullptr;
    FText NameError;
    if(ObjectName.IsEmpty() || ObjectName.Len()>=NAME_SIZE || FName(*ObjectName).IsNone() || !FName(*ObjectName).IsValidObjectName(NameError))
    {UE_LOG(LogTemp,Error,TEXT("Invalid Blueprint objectName for %s"),*Asset);return nullptr;}
    // First implementation rebuilds absent assets only. No existing asset is overwritten.
    if(FPackageName::DoesPackageExist(Asset))
    {UE_LOG(LogTemp,Error,TEXT("Import requires an absent target asset; preserve/move the test baseline first: %s"),*Asset);return nullptr;}
    UClass* Parent=LoadObject<UClass>(nullptr,*Root.GetStringField(ATNames::Valueparent));
    const bool IsWidget=Root.HasField(WidgetState);
    const bool Library=Parent==UBlueprintFunctionLibrary::StaticClass();
    FString Type;Root.GetObjectField(ATNames::Valueproperties)->TryGetStringField(TEXT("BlueprintType"),Type);
    if((Library && Type!=TEXT("BPTYPE_FunctionLibrary")) || (!Library && !Type.IsEmpty() && Type!=TEXT("BPTYPE_Normal")))
    {UE_LOG(LogTemp,Error,TEXT("BlueprintType does not match a supported parent/type pair."));return nullptr;}
    if(!Parent || !(Library || (IsWidget?Parent->IsChildOf(UUserWidget::StaticClass()):(Parent->IsChildOf(AActor::StaticClass()) || IsComponent(Parent) || IsPlainObject(Parent)))))
    {UE_LOG(LogTemp,Error,TEXT("Missing or incompatible parent class for %s: %s"),*Asset,*Root.GetStringField(ATNames::Valueparent));return nullptr;}
    if((IsPlainObject(Parent) || IsComponent(Parent) || Library) && (Root.HasField(RootState) || Root.HasField(Components) || IsWidget))
    {UE_LOG(LogTemp,Error,TEXT("Object, component and function-library Blueprints must omit root, components and widget sections."));return nullptr;}
    UPackage* Package=CreatePackage(*Asset);
    FString Role;
    if(Root.HasField(BlueprintPreviewNames::EditorRole) && (!Root.TryGetStringField(BlueprintPreviewNames::EditorRole,Role) || Role!=BlueprintPreviewNames::Stub))return nullptr;
    auto* BP=FKismetEditorUtilities::CreateBlueprint(Parent,Package,*ObjectName,Library?BPTYPE_FunctionLibrary:BPTYPE_Normal,
        IsWidget?UWidgetBlueprint::StaticClass():UBlueprint::StaticClass(),
        IsWidget?UWidgetBlueprintGeneratedClass::StaticClass():UBlueprintGeneratedClass::StaticClass(),ATNames::ValueBlueprintAssetText);
    if(BP && !Role.IsEmpty())Package->GetMetaData().SetValue(BP,BlueprintPreviewNames::RoleMetadata,*Role);
    if(BP && !RestoreAssetMetadata(BP,Root))
    {UE_LOG(LogTemp,Error,TEXT("Invalid or reserved asset metadata on %s"),*Asset);return nullptr;}
    return BP;
}
bool PopulateImport(UBlueprint* BP,const TSharedPtr<FJsonObject>& Root,const TSet<UClass*>& PendingClasses)
{
    const bool IsWidget=Root->HasField(WidgetState);
    if(!BP || !Apply(BP,*Root->GetObjectField(ATNames::Valueproperties),BlueprintOwned))return false;
    if(!RestoreComponentClassOverrides(BP,*Root))return false;
    if(IsWidget)
    {
        if(Root->HasField(Components) || Root->HasField(RootState))return false;
        auto* Widget=CastChecked<UWidgetBlueprint>(BP);
        auto Data=Root->GetObjectField(WidgetState);
        if(!Keys(*Data,{WidgetRoot,Objects,WidgetAnimations}))return false;
        if(Widget->WidgetTree)Widget->WidgetTree->Rename(nullptr,GetTransientPackage(),REN_DontCreateRedirectors);
        TMap<FString,UObject*> Allocated;
        if(!ImportObjectTree(BP,Data->GetArrayField(Objects),Allocated,PendingClasses))return false;
        Widget->WidgetTree=Cast<UWidgetTree>(Allocated.FindRef(Data->GetStringField(WidgetRoot)));
        if(!Widget->WidgetTree)return false;
        Widget->Animations.Empty();
        if(Data->HasField(WidgetAnimations))for(const auto& Value:Data->GetArrayField(WidgetAnimations))
        {
            auto* Animation=Cast<UWidgetAnimation>(Allocated.FindRef(Value->AsString()));
            if(!Animation)return false;Widget->Animations.Add(Animation);
        }
        bool MissingIdentity=false;
        TSet<FGuid> WidgetIdentities;
        auto CheckIdentity=[&](const UObject* Object)
        {
            const FGuid* Identity=Widget->WidgetVariableNameToGuidMap.Find(Object->GetFName());
            if(!Identity || !Identity->IsValid() || WidgetIdentities.Contains(*Identity))
            {
                UE_LOG(LogTemp,Error,TEXT("Widget/animation %s has a missing, invalid or duplicate editor GUID. Add missing entries with asset_text_codec.py register-widget --id %s; repair existing conflicts in the source GUID map."),*Object->GetName(),*Object->GetName());
                MissingIdentity=true;
            }
            else WidgetIdentities.Add(*Identity);
        };
        Widget->ForEachSourceWidget([&](UWidget* Object){CheckIdentity(Object);});
        for(UWidgetAnimation* Animation:Widget->Animations)CheckIdentity(Animation);
        if(MissingIdentity)return false;
    }
    else if(IsPlainObject(BP->ParentClass) || IsComponent(BP->ParentClass) || IsFunctionLibrary(BP))
    {
        if(Root->HasField(Components) || Root->HasField(RootState))return false;
    }
    else if(Root->HasField(Components))
    {
        if(Root->HasField(RootState) || !ImportComponents(BP,*Root->GetObjectField(Components),PendingClasses))return false;
    }
    else
    {
    if(!BP->SimpleConstructionScript || BP->SimpleConstructionScript->GetAllNodes().Num()!=1)return false;
    USCS_Node* RootNode=BP->SimpleConstructionScript->GetAllNodes()[0];
    auto RootData=Root->GetObjectField(RootState);
    if(!Keys(*RootData,{RootNodeState,RootTemplateState}) ||
       !Apply(RootNode,*RootData->GetObjectField(RootNodeState),RootOwned) ||
       !Apply(RootNode->ComponentTemplate,*RootData->GetObjectField(RootTemplateState),{}))return false;
    }
    for(const auto& Value:Root->GetArrayField(Dependencies))
    {
        FString Dependency;
        if(!Value->TryGetString(Dependency) || !LoadObject<UObject>(nullptr,*Dependency))
        {UE_LOG(LogTemp,Error,TEXT("Cannot load pin default dependency: %s"),*Dependency);return false;}
    }
    BP->NewVariables.Empty();
    for(const auto& Value:Root->GetArrayField(ATNames::Valuevariables))
    {
        FString Text;if(!Value->TryGetString(Text))return false;
        FBPVariableDescription Var;
        const TCHAR* End=FBPVariableDescription::StaticStruct()->ImportText(*Text,&Var,BP,PPF_None,GWarn,ATNames::ValueVariable);
        if(!End || *End!=0 || Var.VarName.IsNone())return false;
        BP->NewVariables.Add(Var);
    }
    TArray<UEdGraph*> OldGraphs;BP->GetAllGraphs(OldGraphs);
    BP->UbergraphPages.Empty();BP->FunctionGraphs.Empty();
    for(UEdGraph* Graph:OldGraphs)Graph->Rename(nullptr,GetTransientPackage(),REN_DontCreateRedirectors);
    Values Pending=Root->GetArrayField(ATNames::Valuegraphs);
    TMap<FString,int32> InterfaceOwners;
    BP->ImplementedInterfaces.Empty();
    if(Root->HasField(Interfaces))for(const auto& Value:Root->GetArrayField(Interfaces))
    {
        auto Item=Value->AsObject();
        if(!Item || !Keys(*Item,{ObjectClass,ATNames::Valuegraphs}))return false;
        UClass* Class=LoadObject<UClass>(nullptr,*Item->GetStringField(ObjectClass));
        if(!Class || !Class->HasAnyClassFlags(CLASS_Interface))return false;
        for(const auto& Existing:BP->ImplementedInterfaces)if(Existing.Interface==Class)return false;
        FBPInterfaceDescription Description;Description.Interface=Class;
        const int32 Index=BP->ImplementedInterfaces.Add(Description);
        for(const auto& Name:Item->GetArrayField(ATNames::Valuegraphs))
        {
            if(InterfaceOwners.Contains(Name->AsString()))return false;
            InterfaceOwners.Add(Name->AsString(),Index);
        }
    }
    TSet<FString> Names;
    TMap<FString,UEdGraph*> GraphById;
    while(Pending.Num())
    {
      bool Progress=false;
      for(int32 Index=0;Index<Pending.Num();)
      {
        auto G=Pending[Index]->AsObject();
        if(!G.IsValid() || !Keys(*G,{ATNames::Valuename,ATNames::Valuekind,ATNames::Valueproperties,ATNames::Valuetext,ATNames::ValuenodeCount,BlueprintNestedGraphs::Owner,BlueprintCallArguments::Requests}))return false;
        const FString Name=G->GetStringField(ATNames::Valuename);
        UObject* Outer=BP;UK2Node_Composite* Composite=nullptr;
        TSharedPtr<FJsonObject> Owner;
        if(G->HasField(BlueprintNestedGraphs::Owner))
        {
            Owner=G->GetObjectField(BlueprintNestedGraphs::Owner);
            if(!Keys(*Owner,{BlueprintNestedGraphs::GraphKey,BlueprintNestedGraphs::NodeKey,BlueprintNestedGraphs::EntryKey,BlueprintNestedGraphs::ExitKey}))return false;
            UEdGraph** Parent=GraphById.Find(Owner->GetStringField(BlueprintNestedGraphs::GraphKey));
            if(!Parent){++Index;continue;}
            Composite=FindObject<UK2Node_Composite>(*Parent,*Owner->GetStringField(BlueprintNestedGraphs::NodeKey));
            if(!Composite || Composite->BoundGraph || G->GetStringField(ATNames::Valuekind)!=BlueprintNestedGraphs::Kind)return false;
            Outer=Composite;
        }
        const FString Scope=Outer->GetPathName()+TEXT(".")+Name;
        if(Name.IsEmpty() || Names.Contains(Scope))return false;Names.Add(Scope);
        UEdGraph* Graph=FBlueprintEditorUtils::CreateNewGraph(Outer,*Name,UEdGraph::StaticClass(),UEdGraphSchema_K2::StaticClass());
        if(!Apply(Graph,*G->GetObjectField(ATNames::Valueproperties),GraphOwned))return false;
        const FString Id=Graph->GraphGuid.ToString(EGuidFormats::Digits);
        if(GraphById.Contains(Id))return false;
        GraphById.Add(Id,Graph);
        const FString Kind=G->GetStringField(ATNames::Valuekind);
        if(Composite){Composite->BoundGraph=Graph;Composite->GetGraph()->SubGraphs.Add(Graph);}
        else if(Kind==ATNames::Valueevent)BP->UbergraphPages.Add(Graph);
        else if(Kind==ATNames::Valuefunction)BP->FunctionGraphs.Add(Graph);
        else if(Kind==InterfaceKind && InterfaceOwners.Contains(Name))
        {
            BP->ImplementedInterfaces[InterfaceOwners.FindChecked(Name)].Graphs.Add(Graph);
            InterfaceOwners.Remove(Name);
        }
        else return false;
        FString NodeText=G->GetStringField(ATNames::Valuetext);
        if(NodeText.Contains(TEXT(".BlueprintTextCallFunction ")))
        {UE_LOG(LogTemp,Error,TEXT("Legacy BPT call text must pass through the compact codec before import."));return false;}
        GraphFactory Factory;Factory.ProcessBuffer(Graph,RF_Transactional,NodeText);
        UEdGraphPin::ResolveAllPinReferences();
        if(Graph->Nodes.Num()!=G->GetIntegerField(ATNames::ValuenodeCount))
        {UE_LOG(LogTemp,Error,TEXT("Native node count mismatch in %s"),*Graph->GetName());return false;}
        if(Composite)
        {
            auto* Entry=FindObject<UK2Node_Tunnel>(Graph,*Owner->GetStringField(BlueprintNestedGraphs::EntryKey));
            auto* Exit=FindObject<UK2Node_Tunnel>(Graph,*Owner->GetStringField(BlueprintNestedGraphs::ExitKey));
            if(!Entry || !Exit || Entry==Exit)return false;
            Composite->InputSinkNode=Entry;Composite->OutputSourceNode=Exit;
            Entry->OutputSourceNode=Composite;Exit->InputSinkNode=Composite;
        }
        Pending.RemoveAt(Index);Progress=true;
      }
      if(!Progress){UE_LOG(LogTemp,Error,TEXT("Missing or cyclic collapsed graph owner."));return false;}
    }
    return InterfaceOwners.Num()==0 && ValidateComponentTemplateOwners(BP) && Supported(BP);
}
bool FinalizeImport(UBlueprint* BP,const TSharedPtr<FJsonObject>& Root)
{
    if(BP->Status==BS_Error || !BP->GeneratedClass)
    {UE_LOG(LogTemp,Error,TEXT("Rebuilt Blueprint failed compilation."));return false;}
    if(Root->HasField(Components))
    {
        auto Data=Root->GetObjectField(Components);
        BP->ComponentTemplates.Empty();
        auto* GC=CastChecked<UBlueprintGeneratedClass>(BP->GeneratedClass);GC->ComponentTemplates.Empty();
        for(const TCHAR* List:{Templates,GeneratedTemplates})for(const auto& Value:Data->GetArrayField(List))
        {
            auto* Template=FindObject<UActorComponent>(BP->GetOutermost(),*Value->AsString());
            if(!Template){UE_LOG(LogTemp,Error,TEXT("Component template missing after compilation: %s"),*Value->AsString());return false;}
            // Retain the declared editor/runtime lists after compilation. Their
            // stock AddComponent owners were checked before compile, so ordinary
            // editor reload/recompile can rebuild the same template ownership.
            BP->ComponentTemplates.AddUnique(Template);
            if(List==GeneratedTemplates)GC->ComponentTemplates.Add(Template);
        }
    }
    if(!Apply(BP->GeneratedClass->GetDefaultObject(),*Root->GetObjectField(ATNames::Valuedefaults),DefaultExclusions(BP)))return false;
    return Supported(BP);
}
bool SaveImport(UBlueprint* BP,const TSharedPtr<FJsonObject>& Root)
{
    FSavePackageArgs Args;Args.TopLevelFlags=RF_Public|RF_Standalone;Args.SaveFlags=SAVE_NoError;
    const FString Filename=FPackageName::LongPackageNameToFilename(Root->GetStringField(ATNames::Valueasset),FPackageName::GetAssetPackageExtension());
    if(UPackage::SavePackage(BP->GetOutermost(),BP,*Filename,Args))return true;
    UE_LOG(LogTemp,Error,TEXT("Cannot save imported Blueprint: %s"),*Filename);return false;
}
bool RestoreBatchObjectDefaults(UBlueprint* BP,const FJsonObject& Root,const TSet<UClass*>& BatchClasses)
{
    // Object rows are deltas against their class CDO. Objects allocated while a
    // peer Blueprint is still being compiled can retain its provisional defaults.
    // Rebase only instances of this batch's classes, after ALL final CDOs exist.
    for(const TCHAR* Section:{Components,WidgetState})if(Root.HasField(Section))
    {
        for(const auto& Value:Root.GetObjectField(Section)->GetArrayField(Objects))
        {
            const auto Row=Value->AsObject();
            UClass* Class=LoadObject<UClass>(nullptr,*Row->GetStringField(ObjectClass));
            if(!Class)return false;
            if(!BatchClasses.Contains(Class))continue;
            UObject* Object=FindObject<UObject>(BP->GetOutermost(),*Row->GetStringField(ObjectId));
            if(!Object || Object->GetClass()!=Class)
            {UE_LOG(LogTemp,Error,TEXT("Batch object missing after compilation: %s"),*Row->GetStringField(ObjectId));return false;}
            const auto Map=Row->GetObjectField(ATNames::Valueproperties);
            UObject* CDO=Class->GetDefaultObject();
            for(TFieldIterator<FProperty> It(Class);It;++It)
            {
                FProperty* P=*It;
                // Match ExportObjectTree's represented fields, including
                // DuplicateTransient. Explicit deltas are restored below.
                if(P->HasAnyPropertyFlags(CPF_Deprecated|CPF_Transient) || Map->HasField(P->GetName()))continue;
                P->CopyCompleteValue_InContainer(Object,CDO);
            }
            if(!Apply(Object,*Map,{}))return false;
        }
    }
    return true;
}
constexpr TCHAR ImportBatchMode[] = TEXT("ImportBatch");
constexpr TCHAR ExportBatchMode[] = TEXT("ExportBatch");
constexpr TCHAR Assets[] = TEXT("assets");
bool Import(const FString& Path,bool Batch=false)
{
    TSharedPtr<FJsonObject> Input;
    if(!Read(Path,Input))return false;
    TArray<TSharedPtr<FJsonObject>> Sources;
    if(Batch)
    {
        if(!Keys(*Input,{Assets}))return false;
        for(const auto& Value:Input->GetArrayField(Assets))Sources.Add(Value->AsObject());
    }
    else Sources.Add(Input);
    if(!Sources.Num())return false;
    // All targets must be absent; allocate every class before importing references.
    TSet<FString> Identities;
    for(const auto& Root:Sources)
    {
        if(!Root)return false;
        const FString Asset=Root->GetStringField(ATNames::Valueasset);
        if(Identities.Contains(Asset) || FPackageName::DoesPackageExist(Asset))
        {UE_LOG(LogTemp,Error,TEXT("Duplicate or existing import target: %s"),*Asset);return false;}
        Identities.Add(Asset);
    }
    for(const auto& Root:Sources)
    {
        const FString ParentPackage=FPackageName::ObjectPathToPackageName(Root->GetStringField(ATNames::Valueparent));
        if(Identities.Contains(ParentPackage))
        {UE_LOG(LogTemp,Error,TEXT("Batch parent classes must already exist; import the parent first: %s"),*ParentPackage);return false;}
    }
    TArray<UBlueprint*> Blueprints;
    for(const auto& Root:Sources)
    {
        auto* BP=CreateImport(*Root);if(!BP)return false;Blueprints.Add(BP);
    }
    TSet<UClass*> PendingClasses;
    for(UBlueprint* BP:Blueprints)PendingClasses.Add(BP->GeneratedClass);
    for(int32 I=0;I<Sources.Num();++I)if(!PopulateImport(Blueprints[I],Sources[I],PendingClasses))return false;
    for(UBlueprint* BP:Blueprints)FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(BP);
    for(UBlueprint* BP:Blueprints)FBlueprintCompilationManager::QueueForCompilation(BP);
    FBlueprintCompilationManager::FlushCompilationQueueAndReinstance();
    // Resolve exchange-only argument requests after all peer declarations exist.
    bool HasArguments=false;
    for(int32 I=0;I<Sources.Num();++I)
    {
        TArray<UEdGraph*> Graphs;Blueprints[I]->GetAllGraphs(Graphs);
        for(const auto& Item:Sources[I]->GetArrayField(ATNames::Valuegraphs))
        {
            const auto G=Item->AsObject();if(!G->HasField(BlueprintCallArguments::Requests))continue;
            const FString Id=G->GetObjectField(ATNames::Valueproperties)->GetStringField(TEXT("GraphGuid"));
            UEdGraph* Graph=nullptr;
            for(UEdGraph* Candidate:Graphs)if(Candidate->GraphGuid.ToString(EGuidFormats::Digits)==Id)Graph=Candidate;
            if(!Graph)return false;
            for(const auto& Pair:G->GetObjectField(BlueprintCallArguments::Requests)->Values)
            {
                auto* Call=FindObject<UK2Node_CallFunction>(Graph,*Pair.Key);
                const auto State=Pair.Value->AsObject();
                if(!Call || Call->GetClass()!=UK2Node_CallFunction::StaticClass() || !State ||
                    !Keys(*State,{BlueprintCallArguments::Overrides,BlueprintCallArguments::Defaults}))return false;
                FString Error;HasArguments=true;
                if(!BlueprintCallArguments::Apply(Call,*State->GetObjectField(BlueprintCallArguments::Overrides),Error))
                {UE_LOG(LogTemp,Error,TEXT("%s.%s: %s"),*Graph->GetName(),*Pair.Key,*Error);return false;}
            }
        }
    }
    if(HasArguments)
    {
        for(UBlueprint* BP:Blueprints)FBlueprintCompilationManager::QueueForCompilation(BP);
        FBlueprintCompilationManager::FlushCompilationQueueAndReinstance();
    }
    for(UBlueprint* BP:Blueprints)if(BP->Status==BS_Error || !BP->GeneratedClass)
    {UE_LOG(LogTemp,Error,TEXT("Rebuilt Blueprint failed compilation: %s"),*BP->GetPathName());return false;}
    // Validate every post-compile default/template before saving any package.
    for(int32 I=0;I<Sources.Num();++I)if(!FinalizeImport(Blueprints[I],Sources[I]))return false;
    TSet<UClass*> BatchClasses;
    for(UBlueprint* BP:Blueprints)BatchClasses.Add(BP->GeneratedClass);
    for(int32 I=0;I<Sources.Num();++I)if(!RestoreBatchObjectDefaults(Blueprints[I],*Sources[I],BatchClasses))return false;
    for(int32 I=0;I<Sources.Num();++I)if(!RestoreNativeDefaults(Blueprints[I],*Sources[I]))return false;
    for(int32 I=0;I<Sources.Num();++I)if(!SaveImport(Blueprints[I],Sources[I]))return false;
    return true;
}
bool ExportBatch(const FString& Path,const FString& Folder)
{
    TSharedPtr<FJsonObject> Input;
    if(!Read(Path,Input) || !Keys(*Input,{Assets}))return false;
    int32 Index=0;
    for(const auto& Value:Input->GetArrayField(Assets))
    {
        if(!Export(Value->AsObject()->GetStringField(ATNames::Valueasset),Folder/FString::Printf(TEXT("%d.native.json"),Index++)))return false;
    }
    return Index>0;
}
}

#include "BlueprintPreviewCatalog.h"
#include "BlueprintObjectTests.h"
#include "BlueprintComponentDefaultsTests.h"
#include "BlueprintNestedGraphTests.h"
#include "BlueprintCallTemplates.h"
#include "BlueprintCallTemplateTests.h"
#include "BlueprintArgumentTests.h"
#include "BlueprintFunctionLibraryTests.h"
#include "BlueprintDataAssets.h"
#include "BlueprintNativeCopy.h"
#include "BlueprintCallMigration.h"

UBlueprintAssetTextCommandlet::UBlueprintAssetTextCommandlet(){IsClient=false;IsServer=false;IsEditor=true;LogToConsole=true;}
int32 UBlueprintAssetTextCommandlet::Main(const FString& Params)
{
    FString Mode,Input,Output,Asset;
    FParse::Value(*Params,ATNames::ValueMode_,Mode);FParse::Value(*Params,ATNames::ValueInput_,Input);
    FParse::Value(*Params,ATNames::ValueOutput_,Output);FParse::Value(*Params,ATNames::ValueAsset_,Asset);
    FString PreviewResources;FParse::Value(*Params,WidgetPreviewResources::ResourcesArgument,PreviewResources);
    if(Mode==TEXT("CopyBlueprint"))return BlueprintNativeCopy::Copy(Input,Asset)?0:11;
    if(Mode==TEXT("MigrateLegacyCalls"))return BlueprintCallMigration::Migrate(Asset)?0:12;
    if(Mode==BlueprintDataAssets::ExportMode)return BlueprintDataAssets::Export(Asset,Output)?0:10;
    if(Mode==BlueprintDataAssets::ApplyMode)return BlueprintDataAssets::Apply(Input,Output)?0:10;
    if(Mode==TEXT("FunctionLibraryFixture"))return BlueprintFunctionLibraryTests::Fixture()?0:9;
    if(Mode==TEXT("FunctionLibraryCheck"))return BlueprintFunctionLibraryTests::Check(FParse::Param(*Params,TEXT("Changed")))?0:9;
    if(Mode==TEXT("ArgumentFixture"))return BlueprintArgumentTests::Fixture()?0:8;
    if(Mode==TEXT("ArgumentRejectCorruption"))return BlueprintArgumentTests::RejectCorruption()?0:8;
    if(Mode==TEXT("ArgumentCheck") || Mode==TEXT("ArgumentReconstruct"))
    {
        int32 Expected=7;FParse::Value(*Params,TEXT("Expected="),Expected);
        return BlueprintArgumentTests::Check(Expected,Mode==TEXT("ArgumentReconstruct"))?0:8;
    }
    if(Mode==BlueprintCallTemplates::Mode)return BlueprintCallTemplates::Build(Input,Output)?0:7;
    if(Mode==BlueprintCallTemplateTests::FixtureMode)return BlueprintCallTemplateTests::Fixture()?0:7;
    if(Mode==BlueprintCallTemplateTests::CheckMode)return BlueprintCallTemplateTests::Check()?0:7;
    if(Mode==TEXT("NestedGraphFixture"))return BlueprintNestedGraphTests::Fixture()?0:6;
    if(Mode==TEXT("NestedGraphCheck"))
    {
        int32 Offset=3;FParse::Value(*Params,TEXT("ExpectedOffset="),Offset);
        return BlueprintNestedGraphTests::Check(Offset)?0:6;
    }
    if(Mode==BlueprintObjectTests::FixtureMode)return BlueprintObjectTests::Fixture(Output)?0:6;
    if(Mode==BlueprintObjectTests::ConsumerMode)return BlueprintObjectTests::Consumer(Asset,Output)?0:6;
    if(Mode==BlueprintObjectTests::CheckMode)return BlueprintObjectTests::Check(Asset)?0:6;
    if(Mode==BlueprintComponentDefaultsTests::FixtureMode)return BlueprintComponentDefaultsTests::Fixture()?0:6;
    if(Mode==BlueprintComponentDefaultsTests::CheckMode)return BlueprintComponentDefaultsTests::Check()?0:6;
    if(Mode==BlueprintPreviewNames::CatalogMode)return BlueprintPreview::Catalog(Input,Output)?0:5;
    if(Mode==BlueprintPreviewNames::MarkStubsMode)return BlueprintPreview::MarkStubs(Input)?0:5;
    if(Mode==ATNames::ValueExport)return AssetText::Export(Asset,Output,PreviewResources)?0:2;
    if(Mode==ATNames::ValueImport)return AssetText::Import(Input)?0:3;
    if(Mode==AssetText::ImportBatchMode)return AssetText::Import(Input,true)?0:3;
    if(Mode==AssetText::ExportBatchMode)return AssetText::ExportBatch(Input,Output)?0:2;
    if(Mode==AssetText::ValidateLegacyDefaultsMode)return AssetText::ValidateLegacyDefaults(Input)?0:3;
    if(Mode==AssetText::LabelsMode)return AssetText::ExportLabels(Output)?0:4;
    return 1;
}
