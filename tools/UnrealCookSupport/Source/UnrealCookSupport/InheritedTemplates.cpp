#include "CookVoyagePackagesCommandlet.h"

#include "Components/ChildActorComponent.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/InheritableComponentHandler.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "GameFramework/Actor.h"

namespace
{
// UChildActorComponent normally fixes the outer during serialization. Do this
// before PreSave so the cook sees a stable archetype and its nested exports.
bool LocalizeChildActor(UChildActorComponent* Component)
{
    AActor* Template = Component->GetChildActorTemplate();
    if (!Template || Template->GetOuter() == Component)
    {
        return true;
    }
    if (!FindObjectFast<AActor>(Component, Template->GetFName()) &&
        !DuplicateObject<AActor>(Template, Component, Template->GetFName()))
    {
        return false;
    }
    Component->PostEditImport();
    AActor* Local = Component->GetChildActorTemplate();
    return Local && Local->GetOuter() == Component && Local->GetFName() == Template->GetFName();
}
}

bool UVoyageCookLibrary::PreserveInstanceTemplates(UClass* Child, UClass* Parent)
{
    auto* Derived = Cast<UBlueprintGeneratedClass>(Child);
    auto* Original = Cast<UBlueprintGeneratedClass>(Parent);
    if (!Derived || !Original || Derived->GetSuperClass() != Original || !IsRunningCookCommandlet())
    {
        UE_LOG(LogTemp, Error, TEXT("Expected a direct Blueprint child and its cooked parent"));
        return false;
    }

    // Existing map instances address inherited fields by unversioned index.
    // Even a compiler-generated UberGraphFrame would shift their indices.
    for (TFieldIterator<FProperty> Field(Derived, EFieldIteratorFlags::ExcludeSuper); Field; ++Field)
    {
        UE_LOG(LogTemp, Error, TEXT("Cannot preserve map instances with child field %s"), *Field->GetPathName());
        return false;
    }
    if (!Original->SimpleConstructionScript)
    {
        return true;
    }
    UInheritableComponentHandler* Handler = Derived->GetInheritableComponentHandler(true);
    if (!Handler)
    {
        UE_LOG(LogTemp, Error, TEXT("Inherited component overrides are disabled"));
        return false;
    }
    for (USCS_Node* Node : Original->SimpleConstructionScript->GetAllNodes())
    {
        const FComponentKey Key(Node);
        if (!Node || !Node->ComponentTemplate || !Key.IsValid())
        {
            UE_LOG(LogTemp, Error, TEXT("Invalid inherited component node %s"), *GetPathNameSafe(Node));
            return false;
        }
        UActorComponent* Local = Handler->CreateOverridenComponentTemplate(Key);
        if (!Local || Local->GetOuter() != Derived || Local->GetClass() != Node->ComponentTemplate->GetClass())
        {
            UE_LOG(LogTemp, Error, TEXT("Cannot override %s"), *Node->ComponentTemplate->GetPathName());
            return false;
        }
        if (auto* Actor = Cast<UChildActorComponent>(Local); Actor && !LocalizeChildActor(Actor))
        {
            UE_LOG(LogTemp, Error, TEXT("Cannot preserve nested template in %s"), *Local->GetPathName());
            return false;
        }
    }
    return true;
}
