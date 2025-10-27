"""
Visual test for displaying sketch faces
"""

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.parser import CADSequence
from core.geometry import GeometryBuilder
from OCC.Display.SimpleGui import init_display
from OCC.Core.Quantity import Quantity_Color, Quantity_TOC_RGB


def display_sketches(json_path: str):
    """Display all sketch faces."""
    sequence = CADSequence.from_json_file(json_path)
    builder = GeometryBuilder()
    display, start_display, add_menu, add_function_to_menu = init_display()

    colors = [
        (0.8, 0.3, 0.3),  # Light Red
        (0.3, 0.8, 0.3),  # Light Green
        (0.3, 0.3, 0.8),  # Light Blue
        (0.8, 0.8, 0.3),  # Light Yellow
        (0.8, 0.3, 0.8),  # Light Magenta
        (0.3, 0.8, 0.8),  # Light Cyan
    ]

    for sketch_idx, sketch in enumerate(sequence.sketches):
        print(f"\nSketch: {sketch.name} on plane {sketch.plane}")

        try:
            faces = builder.build_sketch_face(sketch)

            color_rgb = colors[sketch_idx % len(colors)]
            color = Quantity_Color(color_rgb[0], color_rgb[1], color_rgb[2], Quantity_TOC_RGB)

            for face in faces:
                display.DisplayShape(face, color=color, transparency=0.5, update=False)
            print(f"  {len(faces)} face(s) built successfully")
        except Exception as e:
            print(f"  Error building face: {e}")

    display.FitAll()
    display.View_Iso()
    start_display()


def main():
    parser = argparse.ArgumentParser(description='Display sketch faces')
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

    display_sketches(json_path)


if __name__ == '__main__':
    main()
