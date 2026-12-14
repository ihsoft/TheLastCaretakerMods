#pragma once
// Editor-only HUD value layout checked against the Steam 27024100 mapping.
#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/HUD.h"
#include "HudMessageContracts.generated.h"

// Steam 27024100. The stock task list exposes this private native callback
// through reflection. Only the editor mirror makes it callable in the graph.
UCLASS(BlueprintType)
class VOYAGE_API UVoyageTaskListWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UFUNCTION(BlueprintCallable, Category="Tasks")
    void PlayerInventoryChanged() {}
};

UCLASS(BlueprintType)
class VOYAGE_API UVoyageGameStateWidget : public UUserWidget
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TObjectPtr<UVoyageTaskListWidget> TaskListWidget;
};

UCLASS(BlueprintType)
class VOYAGE_API AVoyageHUD : public AHUD
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadOnly, Category="Tasks") TMap<FName, TObjectPtr<UVoyageGameStateWidget>> GameStateTopWidgets;
};

// Preserve the native field order, including the three byte-backed group enums.
UENUM(BlueprintType)
enum class EVoyageGroupTextValueSource : uint8 { None, Counter, Value };
USTRUCT(BlueprintType)
struct VOYAGE_API FMessageContent
{
    GENERATED_BODY()
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FString UniqueContentKey;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FString Group;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") int32 GroupSize = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText Header;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText Body;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText Footer;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") EVoyageGroupTextValueSource GroupHeaderTextValue = EVoyageGroupTextValueSource::None;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") EVoyageGroupTextValueSource GroupBodyTextValue = EVoyageGroupTextValueSource::None;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") EVoyageGroupTextValueSource GroupFooterTextValue = EVoyageGroupTextValueSource::None;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText GroupHeaderText;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText GroupBodyText;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText GroupFooterText;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") bool bShowIconWhenGrouped = false;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") float duration = 20;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") float Delay = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") bool bShowImage = false;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") TSubclassOf<UUserWidget> SubClass;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") TWeakObjectPtr<UObject> Image;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") bool bMatchImageSize = false;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") int32 DesiredImageWidth = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") int32 DesiredImageHeight = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") float CustomValue = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") int32 CustomCounter = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") UObject* ActionContext = nullptr;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") TMap<UObject*, FText> Actions;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") int32 Priority = 0;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") TArray<TSubclassOf<UUserWidget>> ExtensionSubClasses;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText HeaderFormatting;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText BodyFormatting;
    UPROPERTY(EditAnywhere, BlueprintReadWrite, Category="Messages") FText FooterFormatting;
};
static_assert(sizeof(FMessageContent) == 360, "Stock MessageContent size changed");

UCLASS(BlueprintType)
class VOYAGE_API AVoyagePlayerController : public APlayerController
{
    GENERATED_BODY()
public:
    UPROPERTY(BlueprintReadWrite, Category="Messages") TSubclassOf<UUserWidget> LootMessageSubClass;
    UFUNCTION(BlueprintCallable, Category="Messages")
    bool AddMessageBySlot(FMessageContent MessageContent, int32 Slot, float ThrottleTime) { return true; }
};
