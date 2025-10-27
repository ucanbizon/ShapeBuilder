"""
Main model builder that applies a sequence of operations to construct the final shape.
"""

import logging
from typing import Dict, Optional, List

from OCC.Core.TopoDS import TopoDS_Shape, TopoDS_Face

from core.parser import CADSequence, Sketch, Operation
from core.geometry import GeometryBuilder
from core.operations import OperationProcessor

logger = logging.getLogger(__name__)


class ShapeBuilder:
    """Applies a sequence of CAD operations to build the final 3D model."""

    def __init__(self):
        """Initialize the shape builder."""
        self.geometry_builder = GeometryBuilder()
        self.operation_processor = OperationProcessor()

        # Cache for sketches by name
        self.sketches: Dict[str, Sketch] = {}

        # Cache for built sketch faces (now a list of faces per sketch)
        self.sketch_faces: Dict[str, List[TopoDS_Face]] = {}

        # Current solid shape (result of all operations so far)
        self.current_solid: Optional[TopoDS_Shape] = None

    def build_from_sequence(self, sequence: CADSequence) -> TopoDS_Shape:
        """
        Build a 3D solid shape from a complete CAD sequence.

        Args:
            sequence: CADSequence containing sketches and operations

        Returns:
            Final TopoDS_Shape solid

        Raises:
            ValueError: If sequence is invalid or operations fail
        """
        logger.info(f"Building shape from sequence with {len(sequence.sketches)} sketches and {len(sequence.operations)} operations")

        # Validate sequence
        issues = sequence.validate()
        if issues:
            logger.warning(f"Sequence validation issues: {issues}")

        # Step 1: Build all sketch faces
        logger.info("Step 1: Building sketch faces...")
        self._build_all_sketches(sequence.sketches)

        # Log the surface type of each built sketch face before applying operations
        try:
            from OCC.Core.BRepAdaptor import BRepAdaptor_Surface
            import OCC.Core.GeomAbs as GeomAbs

            def _geomabs_name(value):
                for name in dir(GeomAbs):
                    if not name.startswith("GeomAbs_") and not name.isupper():
                        continue
                    try:
                        if getattr(GeomAbs, name) == value:
                            return name
                    except Exception:
                        continue
                return str(value)

            for name, faces in self.sketch_faces.items():
                for i, face in enumerate(faces):
                    try:
                        adaptor = BRepAdaptor_Surface(face)
                        stype = adaptor.GetType()
                        sname = _geomabs_name(stype)
                        logger.info("Sketch face type: sketch=%s face=%d surface=%s", name, i, sname)
                    except Exception as e:
                        logger.info("Sketch face type: sketch=%s face=%d surface=unknown (%s)", name, i, e)
        except Exception:
            # If OCCT surface inspection fails, continue without blocking
            logger.debug("Could not inspect sketch face surface types")

        # Step 2: Apply operations in sequence
        logger.info("Step 2: Applying operations...")
        self._apply_all_operations(sequence.operations)

        if self.current_solid is None:
            raise ValueError("Failed to build shape: no solid created")

        logger.info("Shape building completed successfully")
        return self.current_solid

    def _build_all_sketches(self, sketches: list[Sketch]) -> None:
        """
        Build faces for all sketches and cache them.

        Args:
            sketches: List of sketches to build
        """
        for sketch in sketches:
            # Store sketch object
            self.sketches[sketch.name] = sketch

            try:
                logger.debug(f"Building sketch: {sketch.name}")
                faces = self.geometry_builder.build_sketch_face(sketch)
                self.sketch_faces[sketch.name] = faces
                logger.debug(f"  ✓ Sketch {sketch.name} built successfully ({len(faces)} face(s))")
            except Exception as e:
                logger.error(f"  ✗ Failed to build sketch {sketch.name}: {e}")
                # Continue building other sketches

        logger.info(f"Built {len(self.sketch_faces)}/{len(sketches)} sketches")

    def _apply_all_operations(self, operations: list[Operation]) -> None:
        """
        Apply all operations in sequence to build the final solid.

        Args:
            operations: List of operations to apply
        """
        i = 0
        n = len(operations)
        while i < n:
            operation = operations[i]
            logger.info(f"Operation {i+1}/{len(operations)}: {operation.type} '{operation.feature_name}' on sketch '{operation.sketch_name}'")

            # Batch consecutive cuts: gather following Cut operations and apply
            # them as a single Cut by fusing their prisms into one compound
            if operation.type == "Cut":
                # Ensure we have a current solid to cut
                if self.current_solid is None:
                    raise ValueError("Cannot perform cut without existing solid")

                # Collect consecutive cut operations
                j = i
                batch_ops = []
                while j < n and operations[j].type == "Cut":
                    batch_ops.append(operations[j])
                    j += 1

                try:
                    # Build prisms for every face in each batch operation
                    prisms = []
                    for op in batch_ops:
                        if op.sketch_name not in self.sketch_faces:
                            raise ValueError(f"Sketch '{op.sketch_name}' not found for operation '{op.feature_name}'")
                        faces = self.sketch_faces[op.sketch_name]
                        sketch = self.sketches[op.sketch_name]

                        for face in faces:
                            # Preserve previous behavior: heal input face before creating prism
                            healed_face = self.operation_processor._heal_shape(face)
                            depth = self.operation_processor._compute_actual_depth(op, self.current_solid, is_cut=True)
                            prism = self.operation_processor._create_prism(healed_face, op, sketch, depth, is_cut=True)
                            prisms.append(prism)

                    # Create a lightweight compound of all prisms (cheap, no heavy fuse)
                    from OCC.Core.BRep import BRep_Builder
                    from OCC.Core.TopoDS import TopoDS_Compound

                    builder = BRep_Builder()
                    compound = TopoDS_Compound()
                    builder.MakeCompound(compound)
                    for p in prisms:
                        builder.Add(compound, p)

                    # Perform a single cut with the compound of prisms
                    result = self.operation_processor._perform_boolean_operation(self.current_solid, compound, 'cut')
                    self.current_solid = result

                    # Log each operation in the batch as completed
                    for op in batch_ops:
                        logger.info(f"  ✓ Operation '{op.feature_name}' completed (batched)")

                except Exception as e:
                    logger.error(f"  ✗ Batched cut operations failed: {e}")
                    raise

                # Advance past the batch
                i = j
                continue

            # Non-cut operation: apply normally
            try:
                self._apply_operation(operation)
                logger.info(f"  ✓ Operation '{operation.feature_name}' completed")
            except Exception as e:
                logger.error(f"  ✗ Operation '{operation.feature_name}' failed: {e}")
                raise

            i += 1

    def _apply_operation(self, operation: Operation) -> None:
        """
        Apply a single operation to the current solid.

        For sketches with multiple faces, the operation is applied to each face.

        Args:
            operation: Operation to apply

        Raises:
            ValueError: If sketch not found or operation fails
        """
        if operation.sketch_name not in self.sketch_faces:
            raise ValueError(f"Sketch '{operation.sketch_name}' not found for operation '{operation.feature_name}'")

        if operation.sketch_name not in self.sketches:
            raise ValueError(f"Sketch object '{operation.sketch_name}' not found")

        faces = self.sketch_faces[operation.sketch_name]
        sketch = self.sketches[operation.sketch_name]

        # Apply operation to each face in the sketch
        for i, face in enumerate(faces):
            if len(faces) > 1:
                logger.debug(f"  Processing face {i+1}/{len(faces)}")

            self.current_solid = self.operation_processor.process_operation(
                operation=operation,
                face=face,
                sketch=sketch,
                current_solid=self.current_solid
            )