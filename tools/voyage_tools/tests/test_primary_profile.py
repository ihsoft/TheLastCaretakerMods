"""Review and code generation boundaries for native primary asset IDs."""

from unittest import TestCase
from unittest.mock import patch

from ..primary_profile import editor_source, normalize, render
from ..reflection import Mappings, Schema, Properties


class ProfileTests(TestCase):
    @classmethod
    def setUpClass(cls):
        base = Mappings.for_build("27024100").classes["VoyageBaseDataAsset"]
        cls.reflection = Mappings({
            "Object": Schema("Object", None, Properties([]), 0),
            base.name: Schema(base.name, "Object", base.properties, base.slots),
            "NewFamily": Schema("NewFamily", base.name, Properties([]), 0),
        }, {})

    def setUp(self):
        self.scan = dict(PrimaryAssetType="NewType", AssetBaseClass="/Script/Voyage.NewFamily",
                         Directories=[dict(Path="/Game/New"), dict(Path="/Game/New")],
                         SpecificAssets=[dict(AssetPath=dict(PackageName="/Game/Other/A", AssetName="A"),
                                              SubPathString="")],
                         bHasBlueprintClasses=False, bIsEditorOnly=False, bIsDynamicAsset=False)
        self.capture = dict(
            settings=dict(PrimaryAssetTypesToScan=[self.scan], bShouldManagerDetermineTypeAndName=True,
                          bShouldGuessTypeAndNameInEditor=True, PrimaryAssetTypeRedirects=[],
                          PrimaryAssetIdRedirects=[], DirectoriesToExclude=[dict(Path="/Game/New/Skip")]),
            defaults=dict(VoyageBaseDataAsset=dict(Type=dict(Name="None"), PrimaryAssetNameOverride="None"),
                          NewFamily=dict(Type=dict(Name="OtherType"), PrimaryAssetNameOverride="Alias")))

    def test_native_defaults_are_independent_of_scan_labels(self):
        profile = normalize(self.capture, self.reflection)
        src = render(profile)
        self.assertIn('TEXT("OtherType"), TEXT("Alias")', src)
        self.assertIn('TEXT("NewType"), {TEXT("NewFamily")', src)
        self.assertIn('TEXT("/Game/New/Skip")', src)
        self.assertIn('TEXT("/Game/Other/A.A")', src)
        self.assertEqual(src.count('TEXT("/Game/New")'), 1)
        profile["idRedirects"] = [{"Old": "Old:A", "New": "New:B"}]
        self.assertEqual(render(profile), src)
        profile["types"]["NewFamily"] = "None"
        self.assertNotEqual(render(profile), src)

    def test_partial_capture_or_unsafe_source_is_rejected(self):
        self.scan["Directories"].append(dict(Path='/Game/New")'))
        with self.assertRaisesRegex(ValueError, "path"):
            normalize(self.capture, self.reflection)
        del self.capture["defaults"]["NewFamily"]
        with self.assertRaisesRegex(ValueError, "NewFamily"):
            normalize(self.capture, self.reflection)

    def test_unprofiled_build_does_not_guess(self):
        with patch("tools.voyage_tools.primary_profile.read", return_value={}):
            with self.assertRaisesRegex(ValueError, "27024100.*new_voyage_mappings.py --primary-assets-only"):
                editor_source("27024100")
