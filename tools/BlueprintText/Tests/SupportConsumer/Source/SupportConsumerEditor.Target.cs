using UnrealBuildTool;
public class SupportConsumerEditorTarget : TargetRules {
    public SupportConsumerEditorTarget(TargetInfo Target) : base(Target) {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.Latest;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("SupportConsumer");
    }
}
