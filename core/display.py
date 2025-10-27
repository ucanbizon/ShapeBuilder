"""
Display and visualization utilities for 3D shapes.
Provides functions to visualize shapes with various display modes and colors.
"""

from typing import Tuple
from OCC.Display.SimpleGui import init_display
from OCC.Core.Quantity import Quantity_Color, Quantity_TOC_RGB
from OCC.Core.TopoDS import TopoDS_Shape

from core.config import DisplayConfig


def visualize_shape(
    shape: TopoDS_Shape,
    color: Tuple[float, float, float] = None,
    title: str = "3D Shape Viewer"
) -> None:
    """
    Visualize a single shape in an interactive 3D viewer.

    Args:
        shape: TopoDS_Shape to display
        color: RGB tuple (0-1 range), default from DisplayConfig
        title: Window title
    """
    if color is None:
        color = DisplayConfig.DEFAULT_SHAPE_COLOR

    # Initialize display
    print(f"\n{'='*70}")
    print(f"{title}")
    print(f"{'='*70}")

    display, start_display, _, _ = init_display()

    # Create color
    quantity_color = Quantity_Color(color[0], color[1], color[2], Quantity_TOC_RGB)

    # Display shape using default opacity (opaque). Use the Quantity_Color
    # created above for color, and let the display manage shading.
    display.DisplayShape(shape, color=quantity_color, update=True)

    # Update display
    display.Context.UpdateCurrentViewer()
    display.FitAll()
    display.View_Iso()

    print(f"Color: RGB{color}")

    print(f"\n{'='*70}")
    print("Controls:")
    print("  - Left mouse drag: Rotate")
    print("  - Middle mouse drag: Pan")
    print("  - Mouse wheel: Zoom")
    print(f"{'='*70}\n")

    # Start the display
    start_display()


