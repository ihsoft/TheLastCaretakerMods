"""Export one stock, cooked or maintained project model using the published GLB exporter."""
import argparse
import json
from pathlib import Path
import sys

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.voyage_tools.exporters import MODEL_MODES, export_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', required=True)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--material-mode', required=True, choices=MODEL_MODES)
    parser.add_argument('--preview-bundle', type=Path, help='Private CUE4Parse folder for ConversionPreview')
    parser.add_argument('--geometry-mode', default='Ordinary', choices=['Ordinary', 'Nanite'])
    parser.add_argument('--game-root', type=Path)
    parser.add_argument('--engine', type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--project', type=Path)
    source.add_argument('--mod-container', type=Path)
    parser.add_argument('--additional-package', action='append', default=[])
    print(json.dumps(export_model(**vars(parser.parse_args()))))


if __name__ == '__main__':
    main()
