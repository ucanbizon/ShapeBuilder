"""
Validation module for CAD sequences, sketches, and operations.
Centralizes all validation logic for better testability and maintainability.
"""

from typing import List, Optional
from core.parser import CADSequence, Sketch, Operation, Segment, Point3D
from core.config import GeometryConfig


def validate_point(point: Point3D, name: str = "Point") -> List[str]:
    """
    Validate a Point3D object.

    Args:
        point: Point3D to validate
        name: Name for error messages

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Check for NaN or infinity
    for attr in ['x', 'y', 'z']:
        value = getattr(point, attr)
        if not isinstance(value, (int, float)):
            issues.append(f"{name}.{attr} is not a number: {value}")
        elif value != value:  # NaN check
            issues.append(f"{name}.{attr} is NaN")
        elif abs(value) == float('inf'):
            issues.append(f"{name}.{attr} is infinite")

    return issues


def validate_segment(segment: Segment) -> List[str]:
    """
    Validate a segment (line or arc).

    Args:
        segment: Segment to validate

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Validate points
    issues.extend(validate_point(segment.start, "Segment.start"))
    issues.extend(validate_point(segment.end, "Segment.end"))

    # Validate arc/circle segments
    if not segment.is_line():
        if segment.center is None:
            issues.append("Arc/circle segment missing center point")
        else:
            issues.extend(validate_point(segment.center, "Segment.center"))

        if segment.radius <= 0:
            issues.append(f"Invalid radius: {segment.radius} (must be > 0)")

        # Check if start/end points are on the circle/arc
        if segment.center is not None and segment.radius > 0:
            from core.utils import point_distance

            start_dist = point_distance(segment.start, segment.center)
            end_dist = point_distance(segment.end, segment.center)

            tolerance = segment.radius * GeometryConfig.ARC_RADIUS_TOLERANCE_FACTOR

            if abs(start_dist - segment.radius) > tolerance:
                issues.append(
                    f"Start point not on arc: distance {start_dist:.6f} != radius {segment.radius:.6f}"
                )

            if abs(end_dist - segment.radius) > tolerance:
                issues.append(
                    f"End point not on arc: distance {end_dist:.6f} != radius {segment.radius:.6f}"
                )

    else:
        # Line segment validation
        from core.utils import point_distance

        length = point_distance(segment.start, segment.end)
        if length < GeometryConfig.ZERO_LENGTH_TOLERANCE:
            issues.append(f"Line segment has zero length: {length:.10f}")

    return issues


def validate_sketch(sketch: Sketch) -> List[str]:
    """
    Validate a sketch.

    Args:
        sketch: Sketch to validate

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Validate plane normal
    issues.extend(validate_point(sketch.plane_normal, f"Sketch '{sketch.name}' plane_normal"))

    # Check plane normal is not zero
    from core.utils import vector_length

    normal_len = vector_length(
        sketch.plane_normal.x,
        sketch.plane_normal.y,
        sketch.plane_normal.z
    )
    if normal_len < GeometryConfig.NORMAL_LENGTH_TOLERANCE:
        issues.append(f"Sketch '{sketch.name}' has zero-length plane normal")

    # Validate plane origin
    issues.extend(validate_point(sketch.plane_origin, f"Sketch '{sketch.name}' plane_origin"))

    # Check for segments
    if len(sketch.segments) == 0:
        issues.append(f"Sketch '{sketch.name}' has no segments")

    # Check for profile segments (non-construction)
    profile_segments = sketch.get_profile_segments()
    if len(profile_segments) == 0:
        issues.append(f"Sketch '{sketch.name}' has no profile segments (all are construction)")

    # Validate each segment
    for i, segment in enumerate(sketch.segments):
        segment_issues = validate_segment(segment)
        for issue in segment_issues:
            issues.append(f"Sketch '{sketch.name}' segment {i}: {issue}")

    return issues


def validate_operation(operation: Operation, sketches: List[Sketch]) -> List[str]:
    """
    Validate an operation.

    Args:
        operation: Operation to validate
        sketches: List of available sketches

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Check operation type
    if operation.type not in ["Extrude", "Cut"]:
        issues.append(f"Operation '{operation.feature_name}' has unknown type: {operation.type}")

    # Check sketch reference
    sketch_names = {s.name for s in sketches}
    if operation.sketch_name not in sketch_names:
        issues.append(
            f"Operation '{operation.feature_name}' references non-existent sketch '{operation.sketch_name}'"
        )

    # Validate depth
    if operation.depth1 <= 0 and operation.end_condition1 not in ["ThroughAll"]:
        issues.append(f"Operation '{operation.feature_name}' has non-positive depth: {operation.depth1}")

    # Validate end condition
    valid_conditions = ["Blind", "MidPlane", "ThroughAll"]
    if operation.end_condition1 not in valid_conditions:
        issues.append(
            f"Operation '{operation.feature_name}' has invalid end_condition1: {operation.end_condition1}"
        )

    return issues


def validate_sequence(sequence: CADSequence) -> List[str]:
    """
    Validate a complete CAD sequence.

    Args:
        sequence: CADSequence to validate

    Returns:
        List of validation issues (empty if valid)
    """
    issues = []

    # Validate all sketches
    for sketch in sequence.sketches:
        issues.extend(validate_sketch(sketch))

    # Validate all operations
    for operation in sequence.operations:
        issues.extend(validate_operation(operation, sequence.sketches))

    # Check for at least one sketch
    if len(sequence.sketches) == 0:
        issues.append("Sequence has no sketches")

    # Check for at least one operation
    if len(sequence.operations) == 0:
        issues.append("Sequence has no operations")

    # Validate first operation is an extrude
    if sequence.operations and sequence.operations[0].type != "Extrude":
        issues.append(
            f"First operation must be Extrude, got {sequence.operations[0].type}"
        )

    return issues
