"""
Process 3D CAD operations (Extrude, Cut) on sketch faces.
"""

import logging
from typing import Optional

from OCC.Core.gp import gp_Vec, gp_Trsf
from OCC.Core.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCC.Core.BRepAlgoAPI import BRepAlgoAPI_Fuse, BRepAlgoAPI_Cut
from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCC.Core.TopoDS import TopoDS_Shape, TopoDS_Face, topods
from OCC.Core.Bnd import Bnd_Box
from OCC.Core.BRepBndLib import brepbndlib
from OCC.Core.ShapeFix import ShapeFix_Shape
from OCC.Core.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopAbs import TopAbs_FACE

from OCC.Core import TopAbs, TopExp, TopoDS
from OCC.Core.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCC.Core.TopExp import TopExp_Explorer
from OCC.Core.TopoDS import topods
from OCC.Core.gp import gp_Trsf

from core.parser import Operation, Sketch, Point3D
from core.config import GeometryConfig, HealingConfig, BooleanConfig
from core.utils import gp_point_distance

logger = logging.getLogger(__name__)


class OperationProcessor:
    """Processes 3D operations to build solid geometry."""

    @staticmethod
    def _compute_bbox_diagonal(shape: TopoDS_Shape) -> float:
        """Compute bounding box diagonal for ThroughAll operations."""
        from OCC.Core.gp import gp_Pnt

        bbox = Bnd_Box()
        brepbndlib.Add(shape, bbox)

        if bbox.IsVoid():
            raise ValueError("Bounding box is void, cannot compute ThroughAll depth")

        xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
        corner_min = gp_Pnt(xmin, ymin, zmin)
        corner_max = gp_Pnt(xmax, ymax, zmax)
        return gp_point_distance(corner_min, corner_max)

    @staticmethod
    def _heal_shape(shape: TopoDS_Shape) -> TopoDS_Shape:
        """Heal/fix shape before boolean operations."""
        fixer = ShapeFix_Shape(shape)
        fixer.SetPrecision(HealingConfig.PRECISION)
        fixer.SetMaxTolerance(HealingConfig.MAX_TOLERANCE)
        fixer.Perform()
        return fixer.Shape()

    @staticmethod
    def _compute_extrusion_vector(plane_normal: Point3D, depth: float,
                                 reverse_direction: bool = False,
                                 flip: bool = False) -> gp_Vec:
        """
        Compute the extrusion vector from plane normal and depth.

        Args:
            plane_normal: Normal vector of the sketch plane
            depth: Extrusion depth
            reverse_direction: Reverse the extrusion direction
            flip: Flip the normal direction

        Returns:
            gp_Vec for extrusion
        """
        # Calculate direction multiplier
        direction = 1.0
        if reverse_direction:
            direction *= -1.0
        if flip:
            direction *= -1.0

        return gp_Vec(
            plane_normal.x * depth * direction,
            plane_normal.y * depth * direction,
            plane_normal.z * depth * direction
        )

    def _compute_face_translation(self,
                                  operation: Operation,
                                  sketch: Sketch,
                                  depth: float,
                                  end_condition: str,
                                  is_cut: bool = False) -> float:
        """
        Compute total translation distance for the face before extrusion/cut.

        Args:
            operation: Operation containing offset parameters
            sketch: Sketch containing plane normal
            depth: Extrusion/cut depth
            end_condition: End condition (Blind, MidPlane, ThroughAll)
            is_cut: True if this is a cut operation (affects ThroughAll behavior)

        Returns:
            Total translation distance along the normal (considering direction flags)
        """
        # Base offset from the sketch plane
        start_offset = operation.from_offset if operation.from_condition == "Offset" else 0.0

        # Additional displacement based on end condition
        if end_condition == "MidPlane":
            # For MidPlane: center around offset position
            # Translation = offset - depth/2
            total_distance = start_offset - depth / 2.0
        elif end_condition == "Blind":
            # For Blind: start at offset position
            total_distance = start_offset
        elif end_condition == "ThroughAll":
            if is_cut:
                # For ThroughAll cut: move back by half depth to ensure we cut through
                total_distance = start_offset - depth / 2.0
            else:
                # For ThroughAll extrude: start at offset
                total_distance = start_offset
        else:
            total_distance = start_offset

        return total_distance

    def _apply_face_translation(self, face: TopoDS_Face, operation, sketch, translation_distance: float, reverse_direction: bool = False):
        """
        Apply translation to face along the sketch normal.
        """
        if abs(translation_distance) < GeometryConfig.ZERO_LENGTH_TOLERANCE:
            return face

        # Compute translation vector. Use the same reverse_direction logic that
        # will be used for the subsequent extrusion so translation and extrusion
        # move in a consistent direction (fixes cuts translating opposite to
        # their extrusion direction).
        translation_vec = self._compute_extrusion_vector(
            sketch.plane_normal,
            translation_distance,
            reverse_direction,
            operation.flip,
        )

        # Apply transformation
        transform = gp_Trsf()
        transform.SetTranslation(translation_vec)
        transformer = BRepBuilderAPI_Transform(face, transform)
        if not transformer.IsDone():
            raise RuntimeError("Failed to apply face translation")

        transformed_shape = transformer.Shape()

        # If it's a single face → return it directly
        if transformed_shape.ShapeType() == TopAbs.TopAbs_FACE:
            return topods.Face(transformed_shape)

        # Otherwise, extract the first face (common for compound/shell results)
        explorer = TopExp_Explorer(transformed_shape, TopAbs.TopAbs_FACE)
        if explorer.More():
            return topods.Face(explorer.Current())

        raise RuntimeError("No face found in transformed shape")


    def _compute_actual_depth(self,
                             operation: Operation,
                             current_solid: Optional[TopoDS_Shape],
                             is_cut: bool = False) -> float:
        """
        Compute actual depth based on end condition.

        Args:
            operation: Operation with depth and end condition
            current_solid: Current solid (for ThroughAll calculations)
            is_cut: Whether this is a cut operation

        Returns:
            Actual depth to use
        """
        if operation.end_condition1 == "ThroughAll":
            if current_solid is not None:
                return self._compute_bbox_diagonal(current_solid) * 2.0
            else:
                if not is_cut:
                    logger.warning("ThroughAll on first extrusion - using default depth")
                return GeometryConfig.DEFAULT_THROUGH_ALL_DEPTH
        return operation.depth1

    def _create_prism(self,
                     face: TopoDS_Face,
                     operation: Operation,
                     sketch: Sketch,
                     depth: float,
                     is_cut: bool = False) -> TopoDS_Shape:
        """
        Create a prism from a face with proper translation and extrusion.

        Args:
            face: Face to extrude
            operation: Operation parameters
            sketch: Sketch containing plane info
            depth: Depth to extrude
            is_cut: Whether this is for a cut operation

        Returns:
            Prism shape
        """
        # Compute translation
        translation_distance = self._compute_face_translation(
            operation, sketch, depth, operation.end_condition1, is_cut
        )

        # Decide extrusion direction: for cuts we generally want to
        # invert the user-provided reverse_direction so the prism goes
        # into the existing solid. Compute this first so the same flag
        # is used for face translation and extrusion.
        reverse = not operation.reverse_direction if is_cut else operation.reverse_direction

        # Apply translation (using the same reverse flag)
        moved_face = self._apply_face_translation(
            face, operation, sketch, translation_distance, reverse
        )

        # Compute extrusion vector
        extrude_vec = self._compute_extrusion_vector(
            sketch.plane_normal, depth, reverse, operation.flip
        )

        # Create prism
        prism_maker = BRepPrimAPI_MakePrism(moved_face, extrude_vec)
        if not prism_maker.IsDone():
            op_type = "cutting solid" if is_cut else "extrusion"
            raise RuntimeError(f"Failed to create {op_type}")

        return prism_maker.Shape()

    def _perform_boolean_operation(self,
                                shape1: TopoDS_Shape,
                                shape2: TopoDS_Shape,
                                operation_type: str) -> TopoDS_Shape:
        """
        Perform boolean operation (fuse or cut) with healing and unify coplanar faces.

        Args:
            shape1: First shape (base solid)
            shape2: Second shape (shape to add or subtract)
            operation_type: "fuse" or "cut"

        Returns:
            Result of boolean operation (healed + unified)
        """
        # Try boolean operation without proactively healing shapes. Healing
        # (ShapeFix.Perform) is expensive. Only run it if the boolean fails or
        # produces an invalid result.
        def _do_boolean(s1, s2):
            if operation_type == "fuse":
                op = BRepAlgoAPI_Fuse(s1, s2)
            elif operation_type == "cut":
                op = BRepAlgoAPI_Cut(s1, s2)
            else:
                raise ValueError(f"Unknown boolean operation: {operation_type}")

            op.SetRunParallel(BooleanConfig.RUN_PARALLEL)
            op.SetFuzzyValue(BooleanConfig.FUZZY_VALUE)
            op.Build()
            return op

        boolean_op = _do_boolean(shape1, shape2)

        # If boolean failed, retry once with healed inputs
        if not boolean_op.IsDone():
            logger.debug("Boolean operation failed on first try; attempting heal+retry")
            try:
                hs1 = self._heal_shape(shape1)
                hs2 = self._heal_shape(shape2)
            except Exception as e:
                logger.warning(f"Healing failed: {e}; cannot recover boolean")
                raise RuntimeError(f"Failed to perform {operation_type} operation and healing failed: {e}")

            boolean_op = _do_boolean(hs1, hs2)

            if not boolean_op.IsDone():
                raise RuntimeError(f"Failed to perform {operation_type} operation after healing")

        result = boolean_op.Shape()

        # Merge coplanar faces (remove visible seams)
        unifier = ShapeUpgrade_UnifySameDomain(result)
        unifier.Build()
        unified = unifier.Shape()

        # Only perform a light ShapeFix if the unified shape appears invalid on
        # subsequent checks or if previous boolean required healing. To avoid
        # always running ShapeFix, we skip unconditional fixer here.
        # If callers need a healed shape, they can call _heal_shape explicitly.
        return unified
    
    def process_operation(self,
                         operation: Operation,
                         face: TopoDS_Face,
                         sketch: Sketch,
                         current_solid: Optional[TopoDS_Shape] = None) -> TopoDS_Shape:
        """
        Process a single operation (Extrude or Cut).

        Args:
            operation: Operation to process
            face: Sketch face for the operation
            sketch: Sketch containing plane information
            current_solid: Current solid (None for first operation)

        Returns:
            Resulting solid shape
        """
        is_cut = operation.type == "Cut"

        if is_cut and current_solid is None:
            raise ValueError("Cannot perform cut without existing solid")

        if operation.type not in ["Extrude", "Cut"]:
            raise ValueError(f"Unknown operation type: {operation.type}")

        logger.debug(f"Processing {operation.type.lower()}: depth={operation.depth1}, end_condition={operation.end_condition1}")

        # Heal input face
        face = self._heal_shape(face)

        # Compute actual depth
        actual_depth = self._compute_actual_depth(operation, current_solid, is_cut)

        # Create prism
        prism_shape = self._create_prism(face, operation, sketch, actual_depth, is_cut)

        # First operation: return directly
        if current_solid is None:
            # For the initial extrusion we still return the prism directly. If
            # callers need a healed shape we can heal on demand, but avoid
            # unconditional ShapeFix here.
            return prism_shape

        # Perform boolean operation
        boolean_type = "cut" if is_cut else "fuse"
        result = self._perform_boolean_operation(current_solid, prism_shape, boolean_type)
        # Do not run ShapeFix unconditionally here; _perform_boolean_operation
        # will have retried with healing if the boolean failed. Return the
        # unified result directly to avoid repeated ShapeFix.Perform calls.
        return result