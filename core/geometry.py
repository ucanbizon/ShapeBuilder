"""
Build geometric primitives (curves, wires, faces) from sketch segments using OCCT.
"""

import logging
from typing import List, Tuple

from OCC.Core.gp import gp_Pnt, gp_Ax2, gp_Circ, gp_Pln
from OCC.Core.GC import GC_MakeSegment, GC_MakeArcOfCircle, GC_MakeCircle
from OCC.Core.BRepBuilderAPI import (
    BRepBuilderAPI_MakeEdge,
    BRepBuilderAPI_MakeWire,
    BRepBuilderAPI_MakeFace
)
from OCC.Core.TopoDS import TopoDS_Edge, TopoDS_Wire, TopoDS_Face
from OCC.Core.ShapeFix import ShapeFix_Wire
from OCC.Core.BRepClass import BRepClass_FaceClassifier
from OCC.Core.TopAbs import TopAbs_IN, TopAbs_OUT
from OCC.Core.Bnd import Bnd_Box
from OCC.Core.BRepBndLib import brepbndlib

from core.parser import Point3D, Segment, Sketch
from core.utils import (
    point3d_to_gp,
    points_match,
    point_distance,
    vector_length,
    create_gp_dir_from_point3d,
    vector_subtract,
    vector_add,
    vector_cross,
    vector_dot,
    vector_scale,
    vector_normalize,
    point_add_vector,
    DISTANCE_TOLERANCE
)
from core.config import GeometryConfig

logger = logging.getLogger(__name__)


class Loop:
    """Represents a closed loop in a sketch (either a circle or chain of segments)."""
    def __init__(self, segments: List[Segment]):
        self.segments = segments
        self.is_single_circle = len(segments) == 1 and segments[0].is_circle
        self._bounding_box = None
        self._center = None
        self._sorted_segments = None  # Cache for sorted chain segments

    def get_bounding_box(self, plane_normal: Point3D) -> Tuple[Point3D, Point3D]:
        """
        Get axis-aligned bounding box (min, max) for the loop using OCCT.

        Uses OCCT's BRepBndLib for accurate, fast bounding box computation.
        If the wire cannot be built, this indicates invalid geometry and raises an error.

        Args:
            plane_normal: Required for building arcs/circles

        Returns:
            Tuple of (min_point, max_point)

        Raises:
            RuntimeError: If wire cannot be built (indicates invalid loop geometry)
        """
        if self._bounding_box is not None:
            return self._bounding_box

        # Build the wire and use OCCT's accurate bounding box
        wire = build_wire_from_loop(self, plane_normal)
        bbox = Bnd_Box()
        brepbndlib.Add(wire, bbox)

        min_pt = bbox.CornerMin()
        max_pt = bbox.CornerMax()

        self._bounding_box = (
            Point3D(min_pt.X(), min_pt.Y(), min_pt.Z()),
            Point3D(max_pt.X(), max_pt.Y(), max_pt.Z())
        )
        return self._bounding_box

    def get_center(self) -> Point3D:
        """Get approximate center of the loop."""
        if self._center is not None:
            return self._center

        min_pt, max_pt = self.get_bounding_box()
        self._center = Point3D(
            (min_pt.x + max_pt.x) / 2,
            (min_pt.y + max_pt.y) / 2,
            (min_pt.z + max_pt.z) / 2
        )
        return self._center

    def get_sorted_segments_with_flags(self) -> List[Tuple[Segment, bool]]:
        """Get segments in connected order with reversal flags (for chains). Returns as-is for single circles."""
        if self._sorted_segments is not None:
            return self._sorted_segments

        if self.is_single_circle:
            self._sorted_segments = [(self.segments[0], False)]
            return self._sorted_segments

        # Sort chain segments into connected order
        from core.geometry import sort_segments
        self._sorted_segments = sort_segments(self.segments)
        return self._sorted_segments


def point_in_circle(point: Point3D, center: Point3D, radius: float) -> bool:
    """Check if a point is inside a circle."""
    dx = point.x - center.x
    dy = point.y - center.y
    dist_sq = dx * dx + dy * dy
    return dist_sq < (radius * radius)




def loop_contains_loop(outer: Loop, inner: Loop, plane_origin: Point3D, plane_normal: Point3D) -> bool:
    """
    Check if outer loop geometrically contains inner loop using OCCT's robust 2D classification.

    Uses OCCT's BRepClass_FaceClassifier which is much faster and more robust than
    Python-based winding number algorithms.

    Strategy:
    1. Quick rejection using bounding boxes
    2. Build a temporary face from the outer loop
    3. Use OCCT classifier to test if a point from the inner loop's boundary is inside the outer face

    Args:
        outer: The outer loop to test
        inner: The inner loop to test
        plane_origin: Origin of the sketch plane
        plane_normal: Normal vector of the sketch plane
    """
    # Quick bounding box check for early rejection
    # Use OCCT-based accurate bounding boxes
    outer_min, outer_max = outer.get_bounding_box(plane_normal)
    inner_min, inner_max = inner.get_bounding_box(plane_normal)

    # If inner's bounding box is not contained in outer's, outer can't contain inner
    if (inner_min.x < outer_min.x or inner_max.x > outer_max.x or
        inner_min.y < outer_min.y or inner_max.y > outer_max.y):
        logger.debug(f"    BBox check failed: inner ({inner_min.x:.4f},{inner_min.y:.4f})-({inner_max.x:.4f},{inner_max.y:.4f}) not in outer ({outer_min.x:.4f},{outer_min.y:.4f})-({outer_max.x:.4f},{outer_max.y:.4f})")
        return False

    # Use a point from the inner loop's boundary (more reliable than center for non-convex shapes)
    # Get the start point of the first segment
    test_point = inner.segments[0].start
    logger.debug(f"    BBox check passed, testing boundary point ({test_point.x:.4f},{test_point.y:.4f})")

    try:
        # Build a temporary face from the outer loop for OCCT classification
        outer_wire = build_wire_from_loop(outer, plane_normal)
        outer_face = build_face(outer_wire, plane_origin, plane_normal)

        # Use OCCT's 2D face classifier
        test_gp_pnt = point3d_to_gp(test_point)
        classifier = BRepClass_FaceClassifier(outer_face, test_gp_pnt, GeometryConfig.DISTANCE_TOLERANCE)

        state = classifier.State()
        is_inside = (state == TopAbs_IN)

        logger.debug(f"    OCCT classification: {'IN' if is_inside else 'OUT/ON'}")
        return is_inside

    except Exception as e:
        # Fallback to simple circle check if OCCT classification fails
        logger.warning(f"    OCCT classification failed ({e}), falling back to simple circle check")

        if outer.is_single_circle:
            # Outer is a circle - use simple distance check
            circle_seg = outer.segments[0]
            result = point_in_circle(test_point, circle_seg.center, circle_seg.radius)
            logger.debug(f"    Circle containment (fallback): {result}")
            return result
        else:
            # No fallback for non-circle cases - re-raise the error
            raise


def separate_loops(segments: List[Segment], plane_normal: Point3D) -> List[Loop]:
    """
    Separate segments into individual closed loops.
    Each circle forms its own loop.
    Connected chain segments form loops (may be multiple disconnected loops).

    Args:
        segments: List of segments to separate
        plane_normal: Plane normal (required for building arcs/circles to validate closure)
    """
    loops = []

    # Separate circles - each is its own loop
    circles = [seg for seg in segments if seg.is_circle]
    logger.debug(f"Found {len(circles)} circles")

    # Filter out degenerate circles (zero or near-zero radius)
    tolerance = GeometryConfig.DISTANCE_TOLERANCE
    for circle in circles:
        if circle.radius <= tolerance:
            logger.warning(f"  Skipping degenerate circle with radius {circle.radius:.9f} (radius ~ 0)")
            continue
        loops.append(Loop([circle]))
        logger.debug(f"  Loop {len(loops)-1}: circle at ({circle.center.x:.4f}, {circle.center.y:.4f}), r={circle.radius:.4f}")

    # Group remaining segments into connected chains
    chain_segments = [seg for seg in segments if not seg.is_circle]
    logger.debug(f"Found {len(chain_segments)} chain segments")

    # Filter out degenerate segments (zero-length or near-zero-length)
    # These can't be built as valid OCCT edges and cause wire building to fail
    tolerance = GeometryConfig.DISTANCE_TOLERANCE
    valid_chain_segments = []
    for seg in chain_segments:
        seg_length = point_distance(seg.start, seg.end)
        if seg_length > tolerance:
            valid_chain_segments.append(seg)
        else:
            logger.warning(f"  Skipping degenerate segment with length {seg_length:.9f} (start==end)")

    if valid_chain_segments:
        # Separate chain segments into disconnected groups
        chain_groups = _separate_disconnected_chains(valid_chain_segments)
        logger.debug(f"  Separated into {len(chain_groups)} disconnected chain group(s)")

        for idx, group in enumerate(chain_groups):
            logger.debug(f"  Creating loop from chain group {idx} with {len(group)} segments")

            # Check if this group forms a closed loop by attempting to build a wire with OCCT
            # OCCT's wire builder will fail if the chain is not closed or improperly connected
            try:
                # Attempt to build wire - this validates the chain is closed and properly connected
                wire = build_wire(group, plane_normal)

                # Successfully built wire - this is a closed loop
                loops.append(Loop(group))
                logger.debug(f"    Loop {len(loops)-1}: chain with {len(group)} segments - OK")

            except RuntimeError as e:
                # Wire building failed - either not closed, disconnected, or other geometry issue
                logger.warning(f"    Chain group {idx} is not a valid closed loop - skipping ({e})")
                continue
            except Exception as e:
                # Unexpected error
                logger.warning(f"    Chain group {idx} failed validation: {e} - skipping")
                continue

    return loops




def _separate_disconnected_chains(segments: List[Segment]) -> List[List[Segment]]:
    """
    Separate chain segments into groups of connected loops.

    Returns a list of segment groups, where each group forms a connected loop.
    """
    if not segments:
        return []

    tolerance = GeometryConfig.DISTANCE_TOLERANCE

    # Spatial hash helper (same scheme used in sort_segments)
    def point_key(p: 'Point3D') -> tuple:
        return (round(p.x / tolerance), round(p.y / tolerance), round(p.z / tolerance))

    # Build lookup: bucket_key -> list of segments touching that bucket
    lookup = {}
    for seg in segments:
        for key in (point_key(seg.start), point_key(seg.end)):
            lookup.setdefault(key, []).append(seg)

    # Offsets to check neighboring buckets to avoid boundary misses
    neighbor_offsets = [-1, 0, 1]

    # Build adjacency by checking neighbor buckets of each segment endpoints
    adjacency = {id(seg): [] for seg in segments}

    for seg in segments:
        seen = set()
        for endpoint in (seg.start, seg.end):
            kx, ky, kz = point_key(endpoint)
            # check neighboring buckets
            for dx in neighbor_offsets:
                for dy in neighbor_offsets:
                    for dz in neighbor_offsets:
                        neighbor_key = (kx + dx, ky + dy, kz + dz)
                        for candidate in lookup.get(neighbor_key, []):
                            if candidate is seg:
                                continue
                            # Compare all endpoint pairs
                            if (points_match(seg.start, candidate.start, tolerance) or
                                points_match(seg.start, candidate.end, tolerance) or
                                points_match(seg.end, candidate.start, tolerance) or
                                points_match(seg.end, candidate.end, tolerance)):
                                cid = id(candidate)
                                if cid not in seen:
                                    adjacency[id(seg)].append(candidate)
                                    seen.add(cid)

    # Fallback: for any segment with no neighbors, do pairwise scan to be safe
    no_neighbors = [seg for seg in segments if not adjacency[id(seg)]]
    if no_neighbors and len(segments) <= 5000:
        # Only do pairwise fallback for manageable sizes to avoid huge cost
        for seg1 in no_neighbors:
            for seg2 in segments:
                if seg1 is seg2:
                    continue
                if (points_match(seg1.start, seg2.start, tolerance) or
                    points_match(seg1.start, seg2.end, tolerance) or
                    points_match(seg1.end, seg2.start, tolerance) or
                    points_match(seg1.end, seg2.end, tolerance)):
                    adjacency[id(seg1)].append(seg2)
                    adjacency[id(seg2)].append(seg1)

    # Group segments into connected components using DFS
    visited = set()
    groups = []

    def dfs(seg, group):
        sid = id(seg)
        if sid in visited:
            return
        visited.add(sid)
        group.append(seg)
        for neighbor in adjacency.get(sid, []):
            if id(neighbor) not in visited:
                dfs(neighbor, group)

    for seg in segments:
        if id(seg) not in visited:
            group = []
            dfs(seg, group)
            if group:
                groups.append(group)

    return groups


def group_loops_by_containment(loops: List[Loop], plane_origin: Point3D, plane_normal: Point3D) -> List[Tuple[Loop, List[Loop]]]:
    """
    Group loops into (outer_loop, [inner_loops]) tuples.

    A loop is considered "outer" if it's not contained by any other loop.
    Inner loops are those contained directly by the outer loop (not nested deeper).

    Args:
        loops: List of Loop objects to analyze
        plane_origin: Origin of the sketch plane
        plane_normal: Normal vector of the sketch plane

    Returns:
        List of (outer_loop, holes) where holes are loops directly inside outer_loop
    """
    if not loops:
        return []

    # Build containment relationships
    # contained_by[i] = set of loop indices that contain loop i
    contained_by = [set() for _ in range(len(loops))]

    logger.debug(f"Checking containment for {len(loops)} loops")
    for i in range(len(loops)):
        for j in range(len(loops)):
            if i != j and loop_contains_loop(loops[j], loops[i], plane_origin, plane_normal):
                contained_by[i].add(j)
                loop_type_i = "circle" if loops[i].is_single_circle else "chain"
                loop_type_j = "circle" if loops[j].is_single_circle else "chain"
                logger.debug(f"  Loop {j} ({loop_type_j}) contains loop {i} ({loop_type_i})")

    # Find outer loops (not contained by anyone)
    outer_indices = [i for i in range(len(loops)) if len(contained_by[i]) == 0]
    logger.debug(f"Outer loop indices: {outer_indices}")
    logger.debug(f"Containment map: {[f'loop{i}:{contained_by[i]}' for i in range(len(loops))]}")

    # If no outer loops found, treat all as individual outer loops
    if not outer_indices:
        logger.warning("No outer loops found - treating all loops as independent")
        return [(loop, []) for loop in loops]

    # Group holes with their immediate parent
    result = []
    for outer_idx in outer_indices:
        outer_loop = loops[outer_idx]
        holes = []

        # Find loops directly contained by this outer loop
        for i in range(len(loops)):
            if i == outer_idx:
                continue

            # Check if loop i is directly inside outer_idx
            # (contained by outer_idx and not contained by any other loop that's also inside outer_idx)
            if outer_idx in contained_by[i]:
                # Check if this is the immediate parent (not nested deeper)
                is_direct_child = True
                for other_idx in contained_by[i]:
                    if other_idx != outer_idx:
                        # There's another loop between outer and this one
                        if outer_idx in contained_by[other_idx]:
                            is_direct_child = False
                            logger.debug(f"  Loop {i} is nested inside loop {other_idx}, not directly in {outer_idx}")
                            break

                if is_direct_child:
                    logger.debug(f"  Loop {i} is a direct hole in loop {outer_idx}")
                    holes.append(loops[i])

        result.append((outer_loop, holes))

    return result


def build_line_edge(segment: Segment) -> TopoDS_Edge:
    """
    Build a straight line edge from a segment.
    Returns an OCCT edge representing the line.
    """
    p1 = point3d_to_gp(segment.start)
    p2 = point3d_to_gp(segment.end)

    if p1.Distance(p2) < GeometryConfig.POINT_COINCIDENCE_TOLERANCE:
        raise ValueError("Line segment has zero length")

    line_maker = GC_MakeSegment(p1, p2)
    if not line_maker.IsDone():
        raise RuntimeError("Failed to create line segment")
    line = line_maker.Value()

    edge_maker = BRepBuilderAPI_MakeEdge(line)
    if not edge_maker.IsDone():
        raise RuntimeError("Failed to create edge from line")
    return edge_maker.Edge()


def build_arc_edge(segment: Segment, plane_normal: Point3D) -> TopoDS_Edge:
    """
    Build an arc edge from a segment.
    Handles both arcs and full circles.
    Returns an OCCT edge.

    Args:
        segment: The arc/circle segment
        plane_normal: Normal vector of the sketch plane (required)
    """
    # Validate radius
    if segment.radius <= 0:
        raise ValueError(f"Invalid radius: {segment.radius}")

    # Convert points to OCCT format
    p_start = point3d_to_gp(segment.start)
    p_end = point3d_to_gp(segment.end)
    p_center = point3d_to_gp(segment.center)

    if segment.is_circle:
        # Full circle case: create circle using center, normal, and radius
        normal = create_gp_dir_from_point3d(plane_normal)
        ax = gp_Ax2(p_center, normal)
        circle = gp_Circ(ax, segment.radius)
        circle_maker = GC_MakeCircle(circle)
        if not circle_maker.IsDone():
            raise RuntimeError("Failed to create circle")

        edge_maker = BRepBuilderAPI_MakeEdge(circle_maker.Value())
        if not edge_maker.IsDone():
            raise RuntimeError("Failed to create edge from circle")
        return edge_maker.Edge()
    else:
        # Arc case: need to find midpoint on arc to define it with 3 points
        # OCCT requires 3 points (start, mid, end) to create an arc

        # Get vectors from center to start and end points
        v_start = vector_subtract(segment.start, segment.center)
        v_end = vector_subtract(segment.end, segment.center)

        # Verify start and end points are on the arc (within tolerance)
        v_start_len = vector_length(*v_start)
        v_end_len = vector_length(*v_end)

        if abs(v_start_len - segment.radius) > GeometryConfig.ARC_RADIUS_TOLERANCE_FACTOR * segment.radius:
            raise ValueError(f"Start point not on arc: distance {v_start_len} != radius {segment.radius}")
        if abs(v_end_len - segment.radius) > GeometryConfig.ARC_RADIUS_TOLERANCE_FACTOR * segment.radius:
            raise ValueError(f"End point not on arc: distance {v_end_len} != radius {segment.radius}")

        # Calculate midpoint on arc
        # For arcs < 180°, the bisector (v_start + v_end) points roughly to the midpoint
        # For 180° arcs, the bisector is zero, so we use the perpendicular instead
        v_sum = vector_add(v_start, v_end)
        sum_len = vector_length(*v_sum)

        if sum_len < GeometryConfig.ZERO_LENGTH_TOLERANCE:
            # Special case: 180° arc (start and end vectors are opposite)
            # Get perpendicular to v_start by rotating 90° around plane normal
            # Using cross product: normal × v_start gives perpendicular in the plane
            normal_vec = (plane_normal.x, plane_normal.y, plane_normal.z)
            perp_vec = vector_cross(normal_vec, v_start)
            perp_len = vector_length(*perp_vec)

            if perp_len < GeometryConfig.ZERO_LENGTH_TOLERANCE:
                raise ValueError("Cannot determine 180° arc midpoint: v_start parallel to plane_normal")

            # Normalize perpendicular vector and scale to radius
            v_mid = vector_scale(perp_vec, segment.radius / perp_len)

            # Apply clockwise direction if needed
            if segment.is_clockwise == 1:
                v_mid = vector_scale(v_mid, -1.0)
        else:
            # Normal case: arc < 180°
            # Normalize the bisector and scale to radius to get midpoint
            v_mid = vector_scale(v_sum, segment.radius / sum_len)

            # Check if we need to take the "long way" around the arc
            # Cross product tells us the natural direction of rotation
            cross = vector_cross(v_start, v_end)
            normal_vec = (plane_normal.x, plane_normal.y, plane_normal.z)
            cross_dot_normal = vector_dot(cross, normal_vec)

            # If cross product aligns with normal (+), natural direction is counter-clockwise
            # If cross product opposes normal (-), natural direction is clockwise
            natural_ccw = cross_dot_normal > 0
            want_ccw = segment.is_clockwise == 0

            # If natural direction matches desired direction, we need the opposite midpoint
            # (take the long way around to get the correct arc)
            if natural_ccw == want_ccw:
                v_mid = vector_scale(v_mid, -1.0)

        # Calculate final midpoint position
        p_mid = point_add_vector(segment.center, v_mid)

        # Create arc using three points: start, mid, end
        arc_maker = GC_MakeArcOfCircle(p_start, p_mid, p_end)
        if not arc_maker.IsDone():
            raise RuntimeError("Failed to create arc from three points")

        edge_maker = BRepBuilderAPI_MakeEdge(arc_maker.Value())
        if not edge_maker.IsDone():
            raise RuntimeError("Failed to create edge from arc")
        return edge_maker.Edge()


def build_edge(segment: Segment, plane_normal: Point3D = None) -> TopoDS_Edge:
    """
    Build an OCCT edge from a segment.
    Automatically detects line vs arc.

    Args:
        segment: Segment to convert
        plane_normal: Plane normal (required for arcs/circles, optional for lines)
    """
    if segment.is_line():
        return build_line_edge(segment)
    else:
        if plane_normal is None:
            raise ValueError("plane_normal required for arc/circle construction")
        return build_arc_edge(segment, plane_normal)


def sort_segments(segments: List['Segment'], tolerance: float = None) -> List[Tuple['Segment', bool]]:
    """
    Sort segments to form a connected chain.

    Takes unordered segments and arranges them into a continuous loop.
    Also determines if each segment needs to be reversed to maintain connectivity.

    Returns:
        List of (segment, reversed) tuples where reversed=True means the segment
        should be traversed from end to start to maintain chain continuity.
    """
    if not segments:
        return []

    tolerance = tolerance or GeometryConfig.DISTANCE_TOLERANCE

    # Helper: Create spatial hash key for point (for fast lookup)
    def point_key(p: 'Point3D') -> tuple:
        return (round(p.x / tolerance), round(p.y / tolerance), round(p.z / tolerance))

    # Helper: Check if two points match within tolerance
    def matches(p1: 'Point3D', p2: 'Point3D') -> bool:
        return points_match(p1, p2, tolerance)

    # Helper: Remove segment from spatial lookup table
    def remove_segment(seg: 'Segment', lookup: dict):
        for key in [point_key(seg.start), point_key(seg.end)]:
            if key in lookup:
                lookup[key] = [s for s in lookup[key] if s != seg]
                if not lookup[key]:
                    del lookup[key]

    # Build spatial lookup: point_key -> segments touching that point
    # This allows O(1) lookup of segments connected to a given point
    lookup = {}
    for seg in segments[1:]:  # Skip first segment (used as starting point)
        for key in [point_key(seg.start), point_key(seg.end)]:
            lookup.setdefault(key, []).append(seg)

    # Start with first segment (not reversed)
    ordered = [(segments[0], False)]

    # Chain segments together by finding next connected segment
    while lookup:
        last_seg, last_rev = ordered[-1]
        # Get the endpoint of the last segment (considering reversal)
        last_end = last_seg.start if last_rev else last_seg.end

        # Find next segment connected to last_end
        # First try the spatial hash lookup for efficiency
        found = None
        candidates = lookup.get(point_key(last_end), [])

        for seg in candidates:
            if matches(seg.start, last_end):
                # Segment connects normally (start to our end)
                found = (seg, False)
                break
            elif matches(seg.end, last_end):
                # Segment connects reversed (end to our end)
                found = (seg, True)
                break

        # If not found in spatial hash (edge case with points near bucket boundaries),
        # do a linear search through all remaining segments
        if not found:
            logger.debug(f"    Spatial hash miss, doing fallback linear search for ({last_end.x:.6f}, {last_end.y:.6f}, {last_end.z:.6f})")
            for remaining_segs in lookup.values():
                for seg in remaining_segs:
                    if matches(seg.start, last_end):
                        found = (seg, False)
                        logger.debug(f"    Found via fallback: segment starts at this point")
                        break
                    elif matches(seg.end, last_end):
                        found = (seg, True)
                        logger.debug(f"    Found via fallback: segment ends at this point (reversed)")
                        break
                if found:
                    break

        if not found:
            logger.error(f"Cannot connect to point ({last_end.x:.6f}, {last_end.y:.6f}, {last_end.z:.6f})")
            raise RuntimeError("Chain segments are not continuously connected to form a single loop.")

        # Add found segment to ordered list and remove from lookup
        ordered.append(found)
        remove_segment(found[0], lookup)

    return ordered


def build_wire(segments: List['Segment'], plane_normal: 'Point3D' = None) -> TopoDS_Wire:
    """
    Build a wire from a list of segments forming a single connected chain.

    A wire is a connected sequence of edges forming a closed or open path.
    This function takes unordered segments, sorts them into a connected chain,
    and builds an OCCT wire with proper edge orientations.

    Note: Full circles are excluded - use build_wires() for sketches with holes.
    """
    if not segments:
        raise ValueError("Cannot build wire from empty segment list")

    # Filter out full circles (they need separate wires)
    chain_segments = [s for s in segments if not s.is_circle]

    if not chain_segments:
        raise ValueError("No chain segments found (only circles)")

    # Sort segments into connected order and determine reversal flags
    sorted_segments_with_flags = sort_segments(chain_segments)

    logger.debug(f"\nBuilding wire from {len(sorted_segments_with_flags)} sorted segments:")
    for i, (segment, is_reversed) in enumerate(sorted_segments_with_flags):
        rev_str = " (REVERSED)" if is_reversed else ""
        logger.debug(f"  [{i}] Start: ({segment.start.x:.6f}, {segment.start.y:.6f}) -> End: ({segment.end.x:.6f}, {segment.end.y:.6f}){rev_str}")

    # Build OCCT wire from edges
    wire_builder = BRepBuilderAPI_MakeWire()

    for segment, is_reversed in sorted_segments_with_flags:
        # Convert segment to OCCT edge
        edge = build_edge(segment, plane_normal)

        # Reverse edge topology if needed to maintain connectivity
        if is_reversed:
            edge.Reverse()

        wire_builder.Add(edge)

    if not wire_builder.IsDone():
        # Wire building failed - this can happen if edges don't connect exactly
        # Try using ShapeFix_Wire to fix connection issues
        logger.warning("Initial wire building failed, attempting to fix with ShapeFix_Wire")

        # Create a wire fixer and try to build/fix the wire from edges
        from OCC.Core.BRep import BRep_Builder
        from OCC.Core.TopoDS import TopoDS_Wire

        # Manually create wire and add edges
        builder = BRep_Builder()
        temp_wire = TopoDS_Wire()
        builder.MakeWire(temp_wire)

        for segment, is_reversed in sorted_segments_with_flags:
            edge = build_edge(segment, plane_normal)
            if is_reversed:
                edge.Reverse()
            builder.Add(temp_wire, edge)

        # Now try to fix it
        fixer = ShapeFix_Wire()
        fixer.Load(temp_wire)
        fixer.SetPrecision(GeometryConfig.DISTANCE_TOLERANCE * 10)  # Use larger tolerance for fixing
        fixer.FixConnected()  # Fix small gaps between edges
        fixer.FixClosed()     # Ensure wire is closed if endpoints match
        fixer.FixReorder()    # Reorder edges if needed

        if not fixer.Wire().IsNull():
            logger.debug("Wire fixed successfully")
            return fixer.Wire()
        else:
            raise RuntimeError("Failed to build wire from segments")

    wire = wire_builder.Wire()

    # Fix small tolerance issues and ensure wire is properly closed
    fixer = ShapeFix_Wire()
    fixer.Load(wire)
    fixer.SetPrecision(GeometryConfig.DISTANCE_TOLERANCE * 10)
    fixer.FixConnected()  # Fix small gaps between edges
    fixer.FixClosed()     # Ensure wire is closed if endpoints match
    fixer.FixReorder()    # Reorder edges if needed

    return fixer.Wire()


def build_wires(segments: List['Segment'], plane_normal: 'Point3D' = None) -> List[TopoDS_Wire]:
    """
    Build multiple wires from segments, separating circles and chain segments.

    Handles sketches with both outer profile and holes (circles).
    - Chain segments (lines/arcs) form the outer profile wire
    - Full circles form separate wires (typically holes)

    Args:
        segments: All segments (including circles)
        plane_normal: Plane normal for arcs/circles

    Returns:
        List of wires where first is outer profile, rest are holes
        [outer_wire, hole1_wire, hole2_wire, ...]
    """
    if not segments:
        return []

    # Separate full circles from chain segments
    # Circles are typically holes in the sketch
    circles = [s for s in segments if s.is_circle]
    chain_segments = [s for s in segments if not s.is_circle]

    wires = []

    # Build main profile wire from connected chain segments
    if chain_segments:
        logger.debug(f"\nBuilding main profile wire from {len(chain_segments)} chain segments")
        chain_wire = build_wire(chain_segments, plane_normal)
        wires.append(chain_wire)

    # Build separate wire for each circle (hole)
    # Each circle forms its own closed wire
    for i, circle_seg in enumerate(circles):
        logger.debug(f"\nBuilding circle wire {i+1} (hole)")
        # Circle edge already forms a closed loop
        edge = build_edge(circle_seg, plane_normal)
        wire_builder = BRepBuilderAPI_MakeWire(edge)

        if not wire_builder.IsDone():
            logger.warning(f": Failed to build wire for circle {i+1}")
            continue

        circle_wire = wire_builder.Wire()
        wires.append(circle_wire)

    logger.debug(f"\nTotal wires built: {len(wires)}")
    return wires


def build_face(wire: TopoDS_Wire, plane_origin: Point3D = None, plane_normal: Point3D = None) -> TopoDS_Face:
    """
    Build a planar face from a wire.
    Wire should be closed.

    Args:
        wire: Wire to build face from
        plane_origin: Optional plane origin (improves robustness)
        plane_normal: Optional plane normal (improves robustness)
    """
    if plane_origin and plane_normal:
        origin = point3d_to_gp(plane_origin)
        normal = create_gp_dir_from_point3d(plane_normal)
        plane = gp_Pln(origin, normal)
        face_maker = BRepBuilderAPI_MakeFace(plane, wire)
    else:
        face_maker = BRepBuilderAPI_MakeFace(wire)

    if not face_maker.IsDone():
        raise RuntimeError("Failed to create face from wire - wire may not be closed or planar")

    return face_maker.Face()


def build_face_with_holes(outer_wire: TopoDS_Wire, hole_wires: List[TopoDS_Wire],
                         plane_origin: Point3D = None, plane_normal: Point3D = None) -> TopoDS_Face:
    """
    Build a planar face with holes.

    Args:
        outer_wire: Outer boundary wire
        hole_wires: List of hole wires (inner boundaries)
        plane_origin: Optional plane origin
        plane_normal: Optional plane normal

    Returns:
        TopoDS_Face with holes
    """
    if plane_origin and plane_normal:
        origin = point3d_to_gp(plane_origin)
        normal = create_gp_dir_from_point3d(plane_normal)
        plane = gp_Pln(origin, normal)
        face_maker = BRepBuilderAPI_MakeFace(plane, outer_wire)
    else:
        face_maker = BRepBuilderAPI_MakeFace(outer_wire)

    for hole_wire in hole_wires:
        face_maker.Add(hole_wire)

    if not face_maker.IsDone():
        raise RuntimeError("Failed to create face with holes")

    return face_maker.Face()


def build_wire_from_loop(loop: Loop, plane_normal: Point3D = None) -> TopoDS_Wire:
    """
    Build a wire from a Loop object.

    Args:
        loop: Loop containing segments (either circle or chain)
        plane_normal: Plane normal for arcs/circles

    Returns:
        TopoDS_Wire representing the loop
    """
    if loop.is_single_circle:
        # Single circle - create wire directly from edge
        circle_seg = loop.segments[0]
        edge = build_edge(circle_seg, plane_normal)
        wire_builder = BRepBuilderAPI_MakeWire(edge)

        if not wire_builder.IsDone():
            raise RuntimeError("Failed to build wire for circle")

        return wire_builder.Wire()
    else:
        # Chain of segments - use existing build_wire function
        return build_wire(loop.segments, plane_normal)


class GeometryBuilder:
    """Builds OCCT geometry from parsed sketch data."""

    def build_sketch_face(self, sketch: Sketch) -> List[TopoDS_Face]:
        """
        Build face(s) from a sketch.
        This is the main entry point for converting a parsed sketch
        into OCCT geometry ready for extrusion/cutting.

        Analyzes the sketch to determine containment relationships:
        - If loops are geometrically nested, inner loops become holes in outer loops
        - If loops are separate, each becomes an independent face

        Args:
            sketch: Parsed sketch object

        Returns:
            List of TopoDS_Face (can be empty, single face, or multiple faces)
        """
        profile_segments = sketch.get_profile_segments()

        if not profile_segments:
            raise ValueError(f"Sketch {sketch.name} has no profile segments")

        # Separate segments into loops
        loops = separate_loops(profile_segments, sketch.plane_normal)

        if not loops:
            raise ValueError(f"Sketch {sketch.name}: No loops could be built")

        logger.info(f"Sketch {sketch.name}: Found {len(loops)} loop(s)")

        # Group loops by containment to determine which are holes
        loop_groups = group_loops_by_containment(loops, sketch.plane_origin, sketch.plane_normal)

        logger.info(f"Sketch {sketch.name}: {len(loop_groups)} independent face(s)")

        # Build faces for each group
        faces = []
        for i, (outer_loop, hole_loops) in enumerate(loop_groups):
            # Build outer wire
            outer_wire = build_wire_from_loop(outer_loop, sketch.plane_normal)

            if hole_loops:
                # Build face with holes
                logger.info(f"  Face {i}: outer loop + {len(hole_loops)} hole(s)")
                hole_wires = [build_wire_from_loop(hole, sketch.plane_normal)
                             for hole in hole_loops]
                face = build_face_with_holes(outer_wire, hole_wires,
                                            sketch.plane_origin, sketch.plane_normal)
            else:
                # Build simple face
                logger.info(f"  Face {i}: single loop (no holes)")
                face = build_face(outer_wire, sketch.plane_origin, sketch.plane_normal)

            faces.append(face)

        return faces

    def build_all_sketches(self, sketches: List[Sketch]) -> dict:
        """
        Build faces for all sketches.
        Returns a dictionary mapping sketch name to list of faces.
        """
        faces = {}
        for sketch in sketches:
            try:
                face_list = self.build_sketch_face(sketch)
                faces[sketch.name] = face_list
            except Exception as e:
                logger.warning(f"Warning: Failed to build sketch {sketch.name}: {e}")

        return faces
