// Editor reflection from Voyage Steam 27024100 mappings. See GAME_DERIVED_SOURCES.md.
#pragma once

#include "Blueprint/UserWidget.h"
#include "BoatHudContracts.h"
#include "VoyageBaseUserWidget.generated.h"

UCLASS(BlueprintType, Blueprintable)
class VOYAGE_API UVoyageBaseUserWidget : public UUserWidget
{
    GENERATED_BODY()

public:
    UPROPERTY() EVoyageRememberState RememberState{};
    UPROPERTY() TObjectPtr<UObject> NavigationContainerRootPanel{};
    UPROPERTY() TObjectPtr<UObject> SubWidgetSwitcher{};
    UPROPERTY() TObjectPtr<UObject> SubTabControlWidget{};
    UPROPERTY() TObjectPtr<UObject> ContentScrollBox{};
    UPROPERTY() TObjectPtr<UObject> ContentScrollControlRoot{};
    UPROPERTY() FVoyageStubEvent OnPreWidgetShow{};
    UPROPERTY() FVoyageStubEvent OnPostWidgetShow{};
    UPROPERTY() FVoyageStubEvent OnPreWidgetRemoved{};
    UPROPERTY() FVoyageStubEvent OnPostWidgetRemoved{};
    UPROPERTY() FVoyageStubEvent OnRequestRemoveFromParent{};
    UPROPERTY() FVoyageStubEvent OnRevealAnimationStarted{};
    UPROPERTY() FVoyageStubEvent OnRevealAnimationFinished{};
    UPROPERTY() FVoyageStubEvent OnHideAnimationStarted{};
    UPROPERTY() FVoyageStubEvent OnHideAnimationFinished{};
    UPROPERTY() FVoyageStubEvent OnWidgetPersistentDataChanged{};
    UPROPERTY() FVoyageFocusableContainerData NavigationContainer{};
    UPROPERTY() int32 DesiredZOrder{};
    UPROPERTY() bool bPlayerScreen{};
    UPROPERTY() bool bRemoveWidgetAfterHideAnim{};
    UPROPERTY() bool bAutoPlayContentAfterReveal{};
    UPROPERTY() bool bAutoRemoveAfterContent{};
    UPROPERTY() int32 ContentScrollPriority{};
    UPROPERTY() float ContentScrollStep{};
    UPROPERTY() bool bAllowContentScrollWithStick{};
    UPROPERTY() bool bAllowContentScrollWithPrevAndNext{};
    UPROPERTY() bool bAllowContentScrollWithZoom{};
    UPROPERTY() bool bUseChildContentScrollBox{};
    UPROPERTY() float ContentScrollSpeed{};
    UPROPERTY() bool bContentScrollUpOnFocusChanged{};
    UPROPERTY() bool bContentScrollByHover{};
    UPROPERTY() bool bUseCinematicInputState{};
    UPROPERTY() FInputState CinematicInputState{};
    UPROPERTY() bool bConsumeNavigationInputs{};
    UPROPERTY() bool bConsumeBackNavigationInput{};
    UPROPERTY() TObjectPtr<UObject> ContextMenuClass{};
    UPROPERTY() TArray<TObjectPtr<UObject>> ContextMenuActions{};
    UPROPERTY() TMap<EUINavigationInputType, int32> NavigationToContextMenuActionMapping{};
    UPROPERTY() TObjectPtr<UObject> NavigationMappingContext{};
    UPROPERTY() TObjectPtr<UObject> RevealAnim{};
    UPROPERTY() TObjectPtr<UObject> HideAnim{};
    UPROPERTY() TObjectPtr<UObject> ContentAnim{};
    UPROPERTY() TObjectPtr<UObject> SoundData{};
    UPROPERTY() bool bOverrideBackNavigation{};
    UPROPERTY() FString WidgetPersistentKey{};
    UPROPERTY() bool bUpdatePersistentGlobally{};
    UPROPERTY() bool bBindToPawn{};
    UPROPERTY() bool bNotifyChildrenOnPawnAssignment{};
};
