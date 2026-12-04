#pragma once
// CALL-TYPE mirror. Steam25956314 / UE5.8.
// Used only for exact Blueprint call signatures; the game supplies the class.
#include "GameFramework/PlayerController.h"
#include "VoyagePlayerController.generated.h"

class UInteractiveObjectComponent;

UCLASS(BlueprintType)
class VOYAGE_API AVoyagePlayerController : public APlayerController
{
    GENERATED_BODY()
public:
    // Editor signature for the stock BP_Container_Base.Interact_OpenTriggered call (Steam 27024100).
    UFUNCTION(BlueprintCallable, Category="Interaction")
    void OnPlayerInteraction(AActor* TargetActor, UInteractiveObjectComponent* InteractiveObject) {}
};
