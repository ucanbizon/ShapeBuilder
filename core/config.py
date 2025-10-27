"""
Configuration constants for ShapeBuilder.
Centralizes all hardcoded values and tolerances.
"""


class GeometryConfig:
    """Configuration for geometric operations and tolerances."""

    # Tolerance values
    DISTANCE_TOLERANCE = 1e-6
    ZERO_LENGTH_TOLERANCE = 1e-10
    NORMAL_LENGTH_TOLERANCE = 1e-10
    POINT_COINCIDENCE_TOLERANCE = 1e-10

    # Arc/circle validation
    ARC_RADIUS_TOLERANCE_FACTOR = 1e-6

    # Default values
    DEFAULT_THROUGH_ALL_DEPTH = 1000.0


class HealingConfig:
    """Configuration for shape healing operations."""

    PRECISION = 1e-6
    MAX_TOLERANCE = 1e-5


class BooleanConfig:
    """Configuration for boolean operations (fuse, cut)."""

    FUZZY_VALUE = 1e-6
    RUN_PARALLEL = True
    # When True, fuse prisms into a single solid before performing a batched Cut.
    # When False, create a TopoDS_Compound of prisms and use that as the tool for a single Cut.
    


class DisplayConfig:
    """Configuration for visualization and display."""

    DEFAULT_SHAPE_COLOR = (0.353, 0.200, 0.063)


class LoggingConfig:
    """Configuration for logging."""

    DEFAULT_FORMAT = '%(levelname)s - %(message)s'
    DEBUG_FORMAT = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
