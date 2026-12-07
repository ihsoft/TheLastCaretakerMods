// Native component substitutions are serialized Blueprint state, not editor UI state.
#pragma once
constexpr TCHAR ComponentClassOverrides[] = TEXT("componentClassOverrides");

bool CheckComponentClassOverride(UBlueprint* BP,FName Name,UClass* Class)
{
    UClass* Parent=BP->ParentClass;
    auto* Original=Parent?FindObject<UActorComponent>(Parent->GetDefaultObject(),*Name.ToString()):nullptr;
    if(!GetAllowNativeComponentClassOverrides() || !Parent || !Parent->IsChildOf(AActor::StaticClass()) ||
       !Original || Original->GetOuter()!=Parent->GetDefaultObject() || !Original->IsDefaultSubobject() ||
       !Class || !Class->HasAnyClassFlags(CLASS_Native) || Class->HasAnyClassFlags(CLASS_Abstract) ||
       !Class->IsChildOf(Original->GetClass()))
    {
        UE_LOG(LogTemp,Error,TEXT("Invalid native component class override %s -> %s: require an existing direct native Actor component, a concrete native subclass and enabled Kismet native component overrides."),*Name.ToString(),*GetPathNameSafe(Class));
        return false;
    }
    return true;
}

bool ExportComponentClassOverrides(UBlueprint* BP,Json& Root)
{
    if(!BP->ComponentClassOverrides.Num())return true;
    TArray<FBPComponentClassOverride> Sorted=BP->ComponentClassOverrides;
    Sorted.Sort([](const auto& A,const auto& B){return A.ComponentName.LexicalLess(B.ComponentName);});
    TSet<FName> Names;Values Rows;
    for(const auto& Override:Sorted)
    {
        if(Names.Contains(Override.ComponentName) || !CheckComponentClassOverride(BP,Override.ComponentName,const_cast<UClass*>(Override.ComponentClass.Get())))return false;
        Names.Add(Override.ComponentName);
        auto Row=MakeShared<FJsonObject>();Row->SetStringField(TEXT("name"),Override.ComponentName.ToString());
        Row->SetStringField(TEXT("class"),Override.ComponentClass->GetPathName());Rows.Add(MakeShared<FJsonValueObject>(Row));
    }
    Root->SetArrayField(ComponentClassOverrides,Rows);return true;
}

bool RestoreComponentClassOverrides(UBlueprint* BP,const FJsonObject& Root)
{
    if(!Root.HasField(ComponentClassOverrides))return true;
    TSet<FName> Names;
    for(const auto& Value:Root.GetArrayField(ComponentClassOverrides))
    {
        auto Row=Value->AsObject();
        if(!Row || !Keys(*Row,{TEXT("name"),TEXT("class")}))return false;
        FString Name,Path;
        if(!Row->TryGetStringField(TEXT("name"),Name) || !Row->TryGetStringField(TEXT("class"),Path) || Name.IsEmpty())return false;
        UClass* Class=LoadObject<UClass>(nullptr,*Path);
        if(Names.Contains(FName(*Name)) || !CheckComponentClassOverride(BP,FName(*Name),Class))return false;
        Names.Add(FName(*Name));BP->ComponentClassOverrides.Emplace(FName(*Name),Class);
    }
    return true;
}
