"""
Visual test for displaying wires from sketches
"""

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.parser import CADSequence
from core.geometry import build_wires
from OCC.Display.SimpleGui import init_display
from OCC.Core.Quantity import Quantity_Color, Quantity_TOC_RGB


def display_wires(json_path: str):
    """Display all wires from all sketches."""
    sequence = CADSequence.from_json_file(json_path)
    display, start_display, add_menu, add_function_to_menu = init_display()

    colors = [
        (1.0, 0.0, 0.0),  # Red
        (0.0, 1.0, 0.0),  # Green
        (0.0, 0.0, 1.0),  # Blue
        (1.0, 1.0, 0.0),  # Yellow
        (1.0, 0.0, 1.0),  # Magenta
        (0.0, 1.0, 1.0),  # Cyan
    ]

    for sketch_idx, sketch in enumerate(sequence.sketches):
        print(f"\nSketch: {sketch.name}")
        profile_segments = sketch.get_profile_segments()

        wires = build_wires(profile_segments, sketch.plane_normal)
        print(f"  Wires built: {len(wires)}")

        color_rgb = colors[sketch_idx % len(colors)]
        color = Quantity_Color(color_rgb[0], color_rgb[1], color_rgb[2], Quantity_TOC_RGB)

        for wire_idx, wire in enumerate(wires):
            display.DisplayShape(wire, color=color, update=False)
            wire_type = "outer" if wire_idx == 0 else f"hole {wire_idx}"
            print(f"    Wire {wire_idx} ({wire_type})")

    display.FitAll()
    display.View_Iso()
    start_display()


def main():
    parser = argparse.ArgumentParser(description='Display wires from sketches')
    parser.add_argument('sequence', choices=['seq1', 'seq2', 'seq3'], help='Sequence to visualize')
    args = parser.parse_args()

    sequences = {
        'seq1': 'data/seq1.json',
        'seq2': 'data/seq2.json',
        'seq3': 'data/seq3.json'
    }

    json_path = sequences[args.sequence]
    if not Path(json_path).exists():
        print(f"Error: File not found at {json_path}")
        return

    display_wires(json_path)


if __name__ == '__main__':
    main()
