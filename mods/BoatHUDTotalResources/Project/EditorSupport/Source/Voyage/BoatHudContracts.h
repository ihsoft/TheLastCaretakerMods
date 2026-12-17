// Editor reflection from Voyage Steam 27024100 mappings. See GAME_DERIVED_SOURCES.md.
#pragma once
#include "CoreMinimal.h"
#include "Engine/DataAsset.h"
#include "Engine/EngineBaseTypes.h"
#include "Engine/EngineTypes.h"
#include "GameFramework/GameUserSettings.h"
#include "InputAction.h"
#include "BoatHudContracts.generated.h"

UENUM()
enum class EVoyageRememberState : uint8 { None = 0, Session = 1, SaveGame = 2 };

DECLARE_DYNAMIC_MULTICAST_DELEGATE(FVoyageStubEvent);

UENUM()
enum class EVoyageFocusLayout : uint8 { Spatial = 0, List = 1, Grid = 2 };

UENUM()
enum class EVoyageFocusEdge : uint8 { Stop = 0, Wrap = 1, Leave = 2 };

USTRUCT()
struct FVoyageFocusEdges
{
    GENERATED_BODY()
public:
    UPROPERTY() EVoyageFocusEdge Up{};
    UPROPERTY() EVoyageFocusEdge Down{};
    UPROPERTY() EVoyageFocusEdge Left{};
    UPROPERTY() EVoyageFocusEdge Right{};
};

UENUM()
enum class EVoyageFocusEntryPolicy : uint8 { Nearest = 0, Remembered = 1, First = 2, Selected = 3 };

USTRUCT()
struct FVoyageFocusExits
{
    GENERATED_BODY()
public:
    UPROPERTY() FName Up{};
    UPROPERTY() FName Down{};
    UPROPERTY() FName Left{};
    UPROPERTY() FName Right{};
};

UENUM()
enum class EVoyageFocusableContainerNavigationType : uint8 { Default = 0, Loop = 1, Espace = 2 };

USTRUCT()
struct FVoyageFocusableContainerEscape
{
    GENERATED_BODY()
public:
    UPROPERTY() int32 Left{};
    UPROPERTY() int32 Right{};
    UPROPERTY() int32 Up{};
    UPROPERTY() int32 Down{};
};

USTRUCT()
struct FVoyageFocusableContainerData
{
    GENERATED_BODY()
public:
    UPROPERTY() bool bUseInnerNavigationContainers{};
    UPROPERTY() int32 NavigationContainerIndex{};
    UPROPERTY() EVoyageFocusLayout Layout{};
    UPROPERTY() FVoyageFocusEdges Edges{};
    UPROPERTY() EVoyageFocusEntryPolicy EntryPolicy{};
    UPROPERTY() bool bSkipInitialFocus{};
    UPROPERTY() FVoyageFocusExits Exits{};
    UPROPERTY() EVoyageFocusableContainerNavigationType Type{};
    UPROPERTY() FVoyageFocusableContainerEscape Escape{};
};

UENUM()
enum class EInputControlContextType : uint8 { Default = 0, Interface = 1, System = 2 };

UENUM()
enum class EInputControlBindType : uint8 { Default = 0, Elevated = 1, Demoted = 2, Ignore = 3 };

USTRUCT()
struct FInputState
{
    GENERATED_BODY()
public:
    UPROPERTY() FString StackName{};
    UPROPERTY() bool bForceGameOnly{};
    UPROPERTY() bool bFocusWidget{};
    UPROPERTY() bool bShowMouseCursor{};
    UPROPERTY() EMouseLockMode MouseLockMode{};
    UPROPERTY() bool bHideCursorDuringCapture{};
    UPROPERTY() bool WidgetConsumesInputs{};
    UPROPERTY() TMap<EInputControlContextType, EInputControlBindType> CustomContext{};
    UPROPERTY() TWeakObjectPtr<UObject> InWidgetToFocus{};
    UPROPERTY() TObjectPtr<UObject> FocusWidgetData{};
    UPROPERTY() int32 Priority{};
};

UENUM()
enum class EUINavigationInputType : uint8 { Any = 0, Select = 1, Back = 2, Next = 3, Prev = 4, Right = 5, Left = 6, Up = 7, Down = 8, Special1 = 9, Special2 = 10, Special3 = 11, Special4 = 12, Special5 = 13, Special6 = 14, Action1 = 15, Action2 = 16, Action3 = 17, Delete = 18 };

UENUM()
enum class EVoyageLanguageType : uint8 { System = 0, English = 1, Finnish = 2, French = 3, German = 4, Japanese = 5, ChineseSimplified = 6, SpanishLatam = 7, PortuguaseBrazil = 8, Swedish = 9, Polish = 10, Russian = 11, Ukrainian = 12, Italian = 13, SpanishSpain = 14, Count = 15 };

UENUM()
enum class EVoyageUpscalingMethod : uint8 { TSR = 0, DLSS = 1, FSR = 2, XeSS = 3, NIS = 4, FXAA = 5, TemporalAA = 6, Off = 7, Count = 8 };

UENUM()
enum class EVoyageFrameGenerationMethod : uint8 { Off = 0, DLSS = 1, FSR = 2, XeSS = 3, Count = 4 };

UENUM()
enum class EVoyageInterfaceMode : uint8 { Default = 0, Hidden = 1, Custom = 2 };

UENUM()
enum class EVoyageColorBlindMode : uint8 { Off = 0, Deuteranope = 1, Protanope = 2, Tritanope = 3 };

UENUM()
enum class EVoyageMotionComfortMarker : uint8 { Off = 0, Cross = 1, X = 2, Circle = 3, Diamond = 4 };

UENUM()
enum class EVoyageMotionComfortFrame : uint8 { Off = 0, Box = 1, Circle = 2, Diamond = 3, CornerTicks = 4, DotRing = 5 };

UENUM()
enum class EVoyageMotionComfortHorizon : uint8 { Off = 0, ScreenFixed = 1, WorldAligned = 2 };

UENUM()
enum class EVoyageMotionComfortColor : uint8 { White = 0, Black = 1, Yellow = 2, Cyan = 3, Magenta = 4, Orange = 5, Custom = 6 };

UENUM()
enum class EVoyageMotionComfortOutline : uint8 { Off = 0, ThinEdge = 1, ThickEdge = 2, SoftShadow = 3, StrongShadow = 4, EdgeAndShadow = 5 };

UENUM()
enum class EVoyageScreenCorner : uint8 { TopLeft = 0, TopRight = 1, BottomLeft = 2, BottomRight = 3 };

UENUM()
enum class EVoyageSubtitleColor : uint8 { White = 0, Yellow = 1, Cyan = 2, Green = 3, Custom = 4 };

UENUM()
enum class EVoyageGamepadButtonStyle : uint8 { Default = 0, Xbox = 1, PS = 2, Switch = 3 };

USTRUCT(BlueprintType)
struct FVoyageCustomGameUserSettings
{
    GENERATED_BODY()
public:
    UPROPERTY() float VolumeMaster{};
    UPROPERTY() float VolumeSfx{};
    UPROPERTY() float VolumeMusic{};
    UPROPERTY() float VolumeMusicCassette{};
    UPROPERTY() float VolumeVO{};
    UPROPERTY() bool bInvertVerticalMouse{};
    UPROPERTY() bool bInvertHorizontalMouse{};
    UPROPERTY() bool bInvertVerticalGamepad{};
    UPROPERTY() bool bInvertHorizontalGamepad{};
    UPROPERTY() int32 SprintMode{};
    UPROPERTY() int32 CrouchMode{};
    UPROPERTY() int32 ADSMode{};
    UPROPERTY() int32 GamepadLayout{};
    UPROPERTY() int32 GamepadCustomLeftTrigger{};
    UPROPERTY() int32 GamepadCustomLeftBumper{};
    UPROPERTY() int32 GamepadCustomLeftStick{};
    UPROPERTY() int32 GamepadCustomRightStick{};
    UPROPERTY() int32 KeyboardLayoutDefaults{};
    UPROPERTY() float MotionBlurAmount{};
    UPROPERTY() float DisplayGamma{};
    UPROPERTY() bool bOnlineFeatures{};
    UPROPERTY() bool bUseMetricUnitSystem{};
    UPROPERTY() bool bUseFirstPersonBoatControls{};
    UPROPERTY() float SensitivityMouse{};
    UPROPERTY() float ADSSensitivityMouse{};
    UPROPERTY() float VerticalSensitivityGamepad{};
    UPROPERTY() float HorizontalSensitivityGamepad{};
    UPROPERTY() float VerticalADSSensitivityGamepad{};
    UPROPERTY() float HorizontalADSSensitivityGamepad{};
    UPROPERTY() int32 AccelerationGamepad{};
    UPROPERTY() float ResolutionScale{};
    UPROPERTY() EVoyageLanguageType LanguageType{};
    UPROPERTY() bool bVideoShowFps{};
    UPROPERTY() bool bVideoShowFrameTime{};
    UPROPERTY() bool bEnableHDR{};
    UPROPERTY() float HDRLevel{};
    UPROPERTY() float HDRUILevel{};
    UPROPERTY() EVoyageUpscalingMethod UpscalingMethod{};
    UPROPERTY() EVoyageFrameGenerationMethod FrameGenerationMethod{};
    UPROPERTY() int32 FrameGenerationModeDLSS{};
    UPROPERTY() int32 DLSSQuality{};
    UPROPERTY() int32 DLSSReflex{};
    UPROPERTY() int32 NISQuality{};
    UPROPERTY() float NISSharpness{};
    UPROPERTY() int32 FSRQuality{};
    UPROPERTY() int32 FrameGenerationModeFSR{};
    UPROPERTY() float FSRSharpness{};
    UPROPERTY() int32 AntiLag{};
    UPROPERTY() int32 XeSSQuality{};
    UPROPERTY() int32 FrameGenerationModeXeSS{};
    UPROPERTY() int32 XeLL{};
    UPROPERTY() float FOV{};
    UPROPERTY() EVoyageInterfaceMode InterfaceGlobal{};
    UPROPERTY() bool bAutoPickup{};
    UPROPERTY() bool bRemoveHeadBob{};
    UPROPERTY() bool bConfirmBuild{};
    UPROPERTY() bool bAutoAddActionBarItems{};
    UPROPERTY() bool bInterfaceHudHolster{};
    UPROPERTY() bool bInterfaceHudQuests{};
    UPROPERTY() bool bInterfaceHudKeybinds{};
    UPROPERTY() bool bInterfaceHudMacroBinds{};
    UPROPERTY() bool bInterfaceHudHolsterKeybinds{};
    UPROPERTY() bool bInterfaceHudCharacter{};
    UPROPERTY() bool bInterfaceHudPrimaryMessages{};
    UPROPERTY() bool bInterfaceHudSecondaryMessages{};
    UPROPERTY() bool bInterfaceHudTertiaryMessages{};
    UPROPERTY() bool bInterfaceHudActions{};
    UPROPERTY() bool bInterfaceHudActionInputs{};
    UPROPERTY() bool bInterfaceHudCrosshair{};
    UPROPERTY() bool bInterfaceHudActionBar{};
    UPROPERTY() bool bInterfaceHudQueue{};
    UPROPERTY() bool bInterfaceHudActionTexts{};
    UPROPERTY() bool bInterfaceHudLocators{};
    UPROPERTY() bool bInterfaceWorldMarkers{};
    UPROPERTY() bool bInterfaceBoatCompass{};
    UPROPERTY() bool bInterfaceBoatAnctor{};
    UPROPERTY() bool bInterfaceBoatSpeedometer{};
    UPROPERTY() bool bInterfaceBoatCharacter{};
    UPROPERTY() EVoyageColorBlindMode ColorBlindMode{};
    UPROPERTY() int32 ColorBlindStrength{};
    UPROPERTY() float ForceFeedbackScale{};
    UPROPERTY() int32 AutoSaveInterval{};
    UPROPERTY() float UIScale{};
    UPROPERTY() int32 QuestTaskListMode{};
    UPROPERTY() float QuestTaskSwitchSeconds{};
    UPROPERTY() bool bOverrideOverlayUIMargin{};
    UPROPERTY() float OverrideOverlayUIMarginSize{};
    UPROPERTY() bool bMotionComfortEnabled{};
    UPROPERTY() float MotionComfortLineThickness{};
    UPROPERTY() bool bMotionComfortMarkerEnabled{};
    UPROPERTY() EVoyageMotionComfortMarker MotionComfortMarker{};
    UPROPERTY() float MotionComfortMarkerSize{};
    UPROPERTY() float MotionComfortMarkerGap{};
    UPROPERTY() float MotionComfortMarkerOffsetX{};
    UPROPERTY() float MotionComfortMarkerOffsetY{};
    UPROPERTY() bool bMotionComfortFrameEnabled{};
    UPROPERTY() EVoyageMotionComfortFrame MotionComfortFrame{};
    UPROPERTY() float MotionComfortFrameInset{};
    UPROPERTY() float MotionComfortFrameDotSize{};
    UPROPERTY() int32 MotionComfortFrameSegments{};
    UPROPERTY() float MotionComfortFrameTickLength{};
    UPROPERTY() bool bMotionComfortHorizonEnabled{};
    UPROPERTY() EVoyageMotionComfortHorizon MotionComfortHorizon{};
    UPROPERTY() float MotionComfortHorizonOffset{};
    UPROPERTY() float MotionComfortHorizonLength{};
    UPROPERTY() bool bMotionComfortHorizonCenterTick{};
    UPROPERTY() bool bMotionComfortHorizonClampToEdge{};
    UPROPERTY() EVoyageMotionComfortColor MotionComfortColor{};
    UPROPERTY() FLinearColor MotionComfortCustomColor{};
    UPROPERTY() float MotionComfortOpacity{};
    UPROPERTY() EVoyageMotionComfortOutline MotionComfortOutline{};
    UPROPERTY() bool bMacroQRCodeHUDEnabled{};
    UPROPERTY() EVoyageScreenCorner MacroQRCodeHUDCorner{};
    UPROPERTY() float MacroQRCodeHUDSize{};
    UPROPERTY() float MacroQRCodeHUDOffsetX{};
    UPROPERTY() float MacroQRCodeHUDOffsetY{};
    UPROPERTY() bool bSubtitles{};
    UPROPERTY() float SubtitleFontSizeMul{};
    UPROPERTY() EVoyageSubtitleColor SubtitleColor{};
    UPROPERTY() FLinearColor SubtitleCustomColor{};
    UPROPERTY() float SubtitleBackground{};
    UPROPERTY() bool bSubtitleSpeakerNames{};
    UPROPERTY() int32 SubtitleWorldLines{};
    UPROPERTY() EVoyageGamepadButtonStyle GamepadButtonStyle{};
    UPROPERTY() int32 UserQualityPreset{};
    UPROPERTY() int32 UserViewDistanceQuality{};
    UPROPERTY() int32 UserAntiAliasingQuality{};
    UPROPERTY() int32 UserShadowQuality{};
    UPROPERTY() int32 UserGlobalIlluminationQuality{};
    UPROPERTY() int32 UserReflectionQuality{};
    UPROPERTY() int32 UserPostProcessQuality{};
    UPROPERTY() int32 UserTextureQuality{};
    UPROPERTY() int32 UserEffectsQuality{};
    UPROPERTY() int32 UserFoliageQuality{};
    UPROPERTY() int32 UserShadingQuality{};
    UPROPERTY() int32 UserLandscapeQuality{};
    UPROPERTY() double ResolutionAspectRatio{};
    UPROPERTY() bool bUseMegaLights{};
    UPROPERTY() bool bUseRayTracing{};
    UPROPERTY() bool bUseRayTraceReflections{};
    UPROPERTY() bool bUseRayTraceShadows{};
    UPROPERTY() bool bUseRayTraceLumen{};
    UPROPERTY() float InteractHoldDuration{};
};

UENUM()
enum class EInputDeviceType : uint8 { Unknown = 0, MouseKeyboard = 1, Gamepad = 2 };

UCLASS()
class VOYAGE_API UVoyageGameUserSettings : public UGameUserSettings
{
    GENERATED_BODY()

public:
    UPROPERTY() FVoyageCustomGameUserSettings CustomSettings{};
    UPROPERTY() int32 ModWarningAcceptedBuild{};
    UPROPERTY() int32 SetupRevision{};
    UPROPERTY() int32 ModTermsAcceptedVersion{};
    UPROPERTY() TArray<FString> DisabledMods{};
    UPROPERTY() TArray<FString> ModLoadOrder{};
    UPROPERTY() bool bModsInstalledGrid{};
    UPROPERTY() bool bModsBrowseGrid{};
    UPROPERTY() bool bModsCreateGrid{};
    UPROPERTY() bool bFindOptimalHardwareSettings{};
    UPROPERTY() uint32 OptimizedHardwareHash{};
    UPROPERTY() EVoyageUpscalingMethod LastGPUBenchmarkUpscaler{};
    UPROPERTY() FVoyageCustomGameUserSettings LastCustomSettings{};
};

UCLASS()
class VOYAGE_API UVoyageInputAction : public UInputAction
{
    GENERATED_BODY()

public:
    UPROPERTY() FText Description{};
};

UCLASS()
class VOYAGE_API UVoyageInputContextAsset : public UDataAsset
{
    GENERATED_BODY()

public:
    UPROPERTY() TMap<EInputDeviceType, TObjectPtr<UObject>> InputMappingContext{};
    UPROPERTY() TObjectPtr<UObject> SwitchGamepadMappingContext{};
    UPROPERTY() EInputControlContextType ContextType{};
    UPROPERTY() EInputControlBindType BindType{};
    UPROPERTY() int32 InputPriorityOffset{};
    UPROPERTY() bool bApplyGamepadLayout{};
    UPROPERTY() TObjectPtr<UObject> ShiftAction{};
    UPROPERTY() TObjectPtr<UObject> CtrlAction{};
    UPROPERTY() TObjectPtr<UObject> AltAction{};
};
