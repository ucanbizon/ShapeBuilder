"""
Visual test for displaying all operations with different colors
"""

import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from core.parser import CADSequence
from core.model import ShapeBuilder
from core.geometry import GeometryBuilder
from core.operations import OperationProcessor
from OCC.Display.SimpleGui import init_display
from OCC.Core.Quantity import Quantity_Color, Quantity_TOC_RGB


def display_operations(json_path: str):
    """Display all operations with different colors and transparency."""
    sequence = CADSequence.from_json_file(json_path)
    geo_builder = GeometryBuilder()
    op_processor = OperationProcessor()
    display, start_display, add_menu, add_function_to_menu = init_display()

    colors = [
        (0.8, 0.3, 0.3),  # Red
        (0.3, 0.8, 0.3),  # Green
        (0.3, 0.3, 0.8),  # Blue
        (0.8, 0.8, 0.3),  # Yellow
        (0.8, 0.3, 0.8),  # Magenta
        (0.3, 0.8, 0.8),  # Cyan
        (0.9, 0.6, 0.3),  # Orange
    ]

    # Build all sketch faces
    sketch_faces = {}
    for sketch in sequence.sketches:
        faces = geo_builder.build_sketch_face(sketch)
        sketch_faces[sketch.name] = faces

    print(f"\nTotal operations: {len(sequence.operations)}")

    current_solid = None
    for op_idx, operation in enumerate(sequence.operations):
        print(f"\nOperation {op_idx + 1}: {operation.type} on {operation.sketch_name}")
        print(f"  Feature: {operation.feature_name}")
        print(f"  Depth: {operation.depth1}")

        try:
            sketch = sequence.get_sketch_by_name(operation.sketch_name)
            faces = sketch_faces[operation.sketch_name]

            # Process operation for each face
            for face in faces:
                current_solid = op_processor.process_operation(operation, face, sketch, current_solid)

            # Display with color
            color_rgb = colors[op_idx % len(colors)]
            color = Quantity_Color(color_rgb[0], color_rgb[1], color_rgb[2], Quantity_TOC_RGB)

            display.DisplayShape(current_solid, color=color, transparency=0.3, update=False)
            print(f"  ✓ Operation completed - {operation.type}")

        except Exception as e:
            print(f"  ✗ Operation failed: {e}")
            import traceback
            traceback.print_exc()

    display.FitAll()
    display.View_Iso()
    print("\nAll operations displayed with transparency")
    start_display()


def main():
    parser = argparse.ArgumentParser(description='Display all operations with different colors')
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

    display_operations(json_path)


if __name__ == '__main__':
    main()
