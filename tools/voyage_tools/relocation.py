"""Relocate a cooked package without renaming Blueprint exports."""

from dataclasses import dataclass

from .assets import virtual_path


@dataclass(frozen=True)
class PackageCopy:
    package: str
    destination: str

    def __post_init__(self):
        virtual_path(self.package)
        virtual_path(self.destination)
        if len(self.package) != len(self.destination) or self.package.casefold() == self.destination.casefold():
            raise ValueError("Package-only relocation requires distinct equal-length paths")

    def source_recipe(self):
        return dict(package=self.package, copyPackage=self.destination)

    def write(self, asset, target, workspace, *, game):
        asset.copy_package(self.destination, target)

        def relocated(value):
            if isinstance(value, list):
                return [relocated(v) for v in value]
            if isinstance(value, dict):
                return {k: relocated(v) for k, v in value.items()}
            if isinstance(value, str):
                return value.replace(self.package, self.destination)
            return value

        return relocated(asset.objects), [dict(copyPackage=self.destination)], True
