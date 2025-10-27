"""
Utility functions for geometry operations, tolerances, and point conversions.
Contains frequently used helper functions extracted from the codebase.
"""

import math
from typing import Tuple
from OCC.Core.gp import gp_Pnt, gp_Dir

from core.config import GeometryConfig


# Export tolerance constants for backward compatibility
DISTANCE_TOLERANCE = GeometryConfig.DISTANCE_TOLERANCE
ZERO_LENGTH_TOLERANCE = GeometryConfig.ZERO_LENGTH_TOLERANCE
NORMAL_LENGTH_TOLERANCE = GeometryConfig.NORMAL_LENGTH_TOLERANCE


def point_to_gp(x: float, y: float, z: float) -> gp_Pnt:
    """
    Convert coordinates to OCCT gp_Pnt.

    Args:
        x, y, z: Coordinates

    Returns:
        gp_Pnt object
    """
    return gp_Pnt(x, y, z)


def point3d_to_gp(point) -> gp_Pnt:
    """
    Convert Point3D to OCCT gp_Pnt.

    Args:
        point: Point3D object with x, y, z attributes

    Returns:
        gp_Pnt object
    """
    return gp_Pnt(point.x, point.y, point.z)


def normalize_vector(x: float, y: float, z: float) -> Tuple[float, float, float]:
    """
    Normalize a 3D vector to unit length.

    Args:
        x, y, z: Vector components

    Returns:
        Normalized vector as (x, y, z) tuple

    Raises:
        ValueError: If vector has zero length
    """
    length = math.sqrt(x*x + y*y + z*z)
    if length < GeometryConfig.ZERO_LENGTH_TOLERANCE:
        raise ValueError("Cannot normalize zero-length vector")
    return x / length, y / length, z / length


def vector_length(x: float, y: float, z: float) -> float:
    """
    Compute length of a 3D vector.

    Args:
        x, y, z: Vector components

    Returns:
        Length of the vector
    """
    return math.sqrt(x*x + y*y + z*z)


def point_distance(p1, p2) -> float:
    """
    Compute distance between two Point3D objects.

    Args:
        p1, p2: Point3D objects with x, y, z attributes

    Returns:
        Euclidean distance between points
    """
    dx = p2.x - p1.x
    dy = p2.y - p1.y
    dz = p2.z - p1.z
    return math.sqrt(dx*dx + dy*dy + dz*dz)


def points_match(p1, p2, tolerance: float = None) -> bool:
    """
    Check if two Point3D objects are within tolerance.

    Args:
        p1, p2: Point3D objects with x, y, z attributes
        tolerance: Distance tolerance (default: from GeometryConfig)

    Returns:
        True if points match within tolerance
    """
    if tolerance is None:
        tolerance = GeometryConfig.DISTANCE_TOLERANCE
    return point_distance(p1, p2) <= tolerance


def gp_point_distance(p1: gp_Pnt, p2: gp_Pnt) -> float:
    """
    Compute distance between two gp_Pnt objects.

    Args:
        p1, p2: gp_Pnt objects

    Returns:
        Euclidean distance between points
    """
    return p1.Distance(p2)


def create_gp_dir(x: float, y: float, z: float) -> gp_Dir:
    """
    Create gp_Dir from vector components with validation.

    Args:
        x, y, z: Direction vector components

    Returns:
        gp_Dir object (automatically normalized by OCCT)

    Raises:
        ValueError: If vector has zero length
    """
    length = math.sqrt(x*x + y*y + z*z)
    if length < GeometryConfig.NORMAL_LENGTH_TOLERANCE:
        raise ValueError("Invalid direction: length is zero")
    return gp_Dir(x, y, z)


def create_gp_dir_from_point3d(normal) -> gp_Dir:
    """
    Create gp_Dir from Point3D normal vector with validation.

    Args:
        normal: Point3D object representing direction vector

    Returns:
        gp_Dir object (automatically normalized by OCCT)

    Raises:
        ValueError: If normal has zero length
    """
    return create_gp_dir(normal.x, normal.y, normal.z)


def vector_subtract(p1, p2) -> Tuple[float, float, float]:
    """
    Subtract two Point3D objects to get a vector (p1 - p2).

    Args:
        p1, p2: Point3D objects with x, y, z attributes

    Returns:
        Tuple of (x, y, z) components
    """
    return (p1.x - p2.x, p1.y - p2.y, p1.z - p2.z)


def vector_add(v1: Tuple[float, float, float], v2: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """
    Add two vectors.

    Args:
        v1, v2: Tuples of (x, y, z) components

    Returns:
        Sum vector as (x, y, z) tuple
    """
    return (v1[0] + v2[0], v1[1] + v2[1], v1[2] + v2[2])


def vector_cross(v1: Tuple[float, float, float], v2: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """
    Compute cross product of two vectors (v1 × v2).

    Args:
        v1, v2: Tuples of (x, y, z) components

    Returns:
        Cross product vector as (x, y, z) tuple
    """
    return (
        v1[1] * v2[2] - v1[2] * v2[1],
        v1[2] * v2[0] - v1[0] * v2[2],
        v1[0] * v2[1] - v1[1] * v2[0]
    )


def vector_dot(v1: Tuple[float, float, float], v2: Tuple[float, float, float]) -> float:
    """
    Compute dot product of two vectors (v1 · v2).

    Args:
        v1, v2: Tuples of (x, y, z) components

    Returns:
        Dot product scalar value
    """
    return v1[0] * v2[0] + v1[1] * v2[1] + v1[2] * v2[2]


def vector_scale(v: Tuple[float, float, float], scale: float) -> Tuple[float, float, float]:
    """
    Scale a vector by a scalar.

    Args:
        v: Tuple of (x, y, z) components
        scale: Scalar multiplier

    Returns:
        Scaled vector as (x, y, z) tuple
    """
    return (v[0] * scale, v[1] * scale, v[2] * scale)


def vector_normalize(v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    """
    Normalize a vector to unit length.

    Args:
        v: Tuple of (x, y, z) components

    Returns:
        Normalized vector as (x, y, z) tuple

    Raises:
        ValueError: If vector has zero length
    """
    length = math.sqrt(v[0]*v[0] + v[1]*v[1] + v[2]*v[2])
    if length < GeometryConfig.ZERO_LENGTH_TOLERANCE:
        raise ValueError("Cannot normalize zero-length vector")
    return (v[0] / length, v[1] / length, v[2] / length)


def point_add_vector(point, vector: Tuple[float, float, float]) -> gp_Pnt:
    """
    Add a vector to a Point3D and return a gp_Pnt.

    Args:
        point: Point3D object with x, y, z attributes
        vector: Tuple of (x, y, z) components to add

    Returns:
        gp_Pnt at point + vector
    """
    return gp_Pnt(point.x + vector[0], point.y + vector[1], point.z + vector[2])