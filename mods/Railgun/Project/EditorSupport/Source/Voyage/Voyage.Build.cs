using UnrealBuildTool;
public class Voyage : ModuleRules
{
    public Voyage(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        bUseUnity = false;
        PublicDependencyModuleNames.AddRange(new[] { "Core", "CoreUObject", "Engine", "UMG", "EnhancedInput", "ModularGameplay", "PhysicsCore" });
    }
}
