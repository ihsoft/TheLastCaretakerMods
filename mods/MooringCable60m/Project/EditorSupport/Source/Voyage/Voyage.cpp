#include "ModulesConnectCable.h"
#include "Modules/ModuleManager.h"
IMPLEMENT_MODULE(FDefaultModuleImpl, Voyage)

AUtilityCable::AUtilityCable()
{
    Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
    SetRootComponent(Root);
    SphereA = CreateDefaultSubobject<USphereComponent>(TEXT("SphereA"));
    SphereB = CreateDefaultSubobject<USphereComponent>(TEXT("SphereB"));
    Cable = CreateDefaultSubobject<UVoyageCableComponent>(TEXT("Cable"));
    PersistentActorComponent = CreateDefaultSubobject<UVoyagePersistentActorComponent>(TEXT("PersistentActorComponent"));
    SphereA->SetupAttachment(Root);
    SphereB->SetupAttachment(Root);
    Cable->SetupAttachment(SphereA);
}

AModulesConnectCable::AModulesConnectCable()
{
    ConnectorMeshA = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ConnectorMeshA"));
    ConnectorMeshB = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("ConnectorMeshB"));
    AudioComponent = CreateDefaultSubobject<UAudioComponent>(TEXT("AudioComponent"));
    AudioComponentExtend = CreateDefaultSubobject<UAudioComponent>(TEXT("AudioComponentExtend"));
    ConnectorMeshA->SetupAttachment(SphereA);
    ConnectorMeshB->SetupAttachment(SphereB);
    AudioComponent->SetupAttachment(SphereA);
    AudioComponentExtend->SetupAttachment(AudioComponent);
}
