"""
Standalone test: Create a rectangular prism with 5 cylindrical holes cut through it.
Demonstrates boolean cut operations to create holes in a solid block.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from OCC.Core.gp import gp_Pnt, gp_Vec, gp_Ax2, gp_Dir
from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_MakeEdge, BRepBuilderAPI_MakeWire
from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakePrism, BRepPrimAPI_MakeBox
from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Cut
from OCC.Core.GC import GC_MakeCircle
from OCC.Display.SimpleGui import init_display
from OCC.Core.Quantity import Quantity_Color, Quantity_TOC_RGB


# Circle data from g07.json
circles = [
    {
        "Center": {"X": -0.13849999999999985, "Y": -0.12019999999999995, "Z": 0.0},
        "Radius": 0.0014000000000000022
    },
    {
        "Center": {"X": -0.12349999999999983, "Y": -0.12019999999999992, "Z": 0.0},
        "Radius": 0.0014000000000000022
    },
    {
        "Center": {"X": -0.10849999999999983, "Y": -0.12019999999999995, "Z": 0.0},
        "Radius": 0.0014000000000000022
    },
    {
        "Center": {"X": -0.10849999999999983, "Y": -0.11019999999999996, "Z": 0.0},
        "Radius": 0.0014000000000000022
    },
    {
        "Center": {"X": -0.13849999999999985, "Y": -0.11019999999999996, "Z": 0.0},
        "Radius": 0.0014000000000000022
    }
]


def create_circle_wire(center_dict, radius):
    """Create a wire from a circle."""
    center = gp_Pnt(center_dict["X"], center_dict["Y"], center_dict["Z"])

    # Create circle on XY plane (normal = Z axis)
    axis = gp_Ax2(center, gp_Dir(0, 0, 1))
    circle_maker = GC_MakeCircle(axis, radius)

    if not circle_maker.IsDone():
        raise ValueError(f"Failed to create circle at {center_dict}")

    circle = circle_maker.Value()
    edge = BRepBuilderAPI_MakeEdge(circle).Edge()
    wire = BRepBuilderAPI_MakeWire(edge).Wire()

    return wire


def extrude_wire(wire, depth):
    """Extrude a wire along Z-axis."""
    extrusion_vec = gp_Vec(0, 0, depth)
    prism = BRepPrimAPI_MakePrism(wire, extrusion_vec)

    if not prism.IsDone():
        raise ValueError("Extrusion failed")

    return prism.Shape()


def main():
    """Create a rectangular prism with 5 cylindrical holes cut through it."""
    print("Creating rectangular prism with 5 cylindrical holes...")

    # Step 1: Create the rectangular prism (box)
    # Calculate bounding box from circle positions with padding
    min_x = min(c["Center"]["X"] for c in circles) - 0.01
    max_x = max(c["Center"]["X"] for c in circles) + 0.01
    min_y = min(c["Center"]["Y"] for c in circles) - 0.01
    max_y = max(c["Center"]["Y"] for c in circles) + 0.01
    z_start = -0.005
    z_end = 0.015  # Total height of 0.02

    print(f"\n  Creating box: X=[{min_x:.4f}, {max_x:.4f}], "
          f"Y=[{min_y:.4f}, {max_y:.4f}], Z=[{z_start:.4f}, {z_end:.4f}]")

    corner = gp_Pnt(min_x, min_y, z_start)
    box_maker = BRepPrimAPI_MakeBox(corner, max_x - min_x, max_y - min_y, z_end - z_start)
    box = box_maker.Shape()

    print(f"  ✓ Box created")

    # Step 2: Create cylinders for cutting
    print("\n  Creating cylinders for holes:")
    depth = z_end - z_start + 0.001  # Slightly longer to ensure clean cut

    # Scale up the radius to make holes visible (original is 0.0014, too small!)
    hole_radius = 0.003  # Make holes larger for visibility

    cylinders = []
    for i, circle_data in enumerate(circles):
        print(f"    Cylinder {i+1}: Center=({circle_data['Center']['X']:.4f}, "
              f"{circle_data['Center']['Y']:.4f}), Radius={hole_radius:.4f}")

        # Create circle at z_start (bottom of box)
        center_dict = circle_data["Center"].copy()
        center_dict["Z"] = z_start - 0.0005  # Start slightly below

        wire = create_circle_wire(center_dict, hole_radius)
        cylinder = extrude_wire(wire, depth)
        cylinders.append(cylinder)

    print(f"  ✓ Created {len(cylinders)} cylinders")

    # Step 3: Cut holes from the box
    print("\n  Performing boolean cut operations:")
    result = box

    for i, cylinder in enumerate(cylinders):
        print(f"    Cutting hole {i+1}...")
        cut_op = BRepAlgoAPI_Cut(result, cylinder)
        cut_op.Build()

        if not cut_op.IsDone():
            print(f"    WARNING: Cut operation {i+1} failed, skipping...")
            continue

        result = cut_op.Shape()

    print(f"  ✓ Cut operations completed")

    # Step 4: Visualize
    print("\nOpening 3D viewer...")
    display, start_display, add_menu, add_function_to_menu = init_display()

    # Display the box in light blue
    box_color = Quantity_Color(0.7, 0.7, 0.9, Quantity_TOC_RGB)
    display.DisplayShape(result, color=box_color, update=False)

    # Display the cylinders in red to see if they intersect
    cyl_color = Quantity_Color(1.0, 0.0, 0.0, Quantity_TOC_RGB)
    for cylinder in cylinders:
        display.DisplayShape(cylinder, color=cyl_color, transparency=0.5, update=False)

    print("\nViewing:")
    print("  - Light blue: Result box (should have holes)")
    print("  - Red (transparent): Cylinders (to verify positioning)")

    display.FitAll()
    display.View_Iso()
    start_display()


if __name__ == '__main__':
    main()
