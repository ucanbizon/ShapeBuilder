"""
CAD Operation Parser
Parses JSON sequences of CAD operations and sketches into Python dataclasses
"""

import json
from dataclasses import dataclass
from typing import List, Dict, Optional
from pathlib import Path


@dataclass
class Point3D:
    """Represents a 3D point"""
    x: float = 0.0
    y: float = 0.0
    z: float = 0.0

    @classmethod
    def from_dict(cls, data: Dict) -> 'Point3D':
        """Create Point3D from dictionary with X, Y, Z keys"""
        return cls(x=data.get('X', 0.0), y=data.get('Y', 0.0), z=data.get('Z', 0.0))
    
    def __repr__(self) -> str:
        return f"Point3D({self.x:.6f}, {self.y:.6f}, {self.z:.6f})"


@dataclass
class Segment:
    """Represents a sketch segment (Line or Arc)"""
    type: str  # "Line" or "Arc"
    start: Point3D
    end: Point3D
    center: Optional[Point3D]  # Only for arcs
    radius: float
    is_circle: bool  # True if arc is a complete circle
    is_construction: bool  # Construction geometry (not part of profile)
    is_clockwise: int  # 1 = clockwise, 0 = counter-clockwise

    @classmethod
    def from_dict(cls, data: Dict) -> 'Segment':
        """Create Segment from dictionary"""
        raw_clockwise = data.get('IsClockwise', 0)
        return cls(
            type=data['Type'],
            start=Point3D.from_dict(data['Start']),
            end=Point3D.from_dict(data['End']),
            center=Point3D.from_dict(data['Center']) if data.get('Center') else None,
            radius=data.get('Radius', 0.0),
            is_circle=data.get('IsCircle', False),
            is_construction=data.get('IsConstruction', False),
            is_clockwise=1 if raw_clockwise == 1 else 0
        )
    
    def is_line(self) -> bool:
        """Check if segment is a line"""
        return self.type == "Line"
    
    def is_arc(self) -> bool:
        """Check if segment is an arc"""
        return self.type == "Arc"
    
    def __repr__(self) -> str:
        if self.is_line():
            return f"Line({self.start} -> {self.end})"
        elif self.is_circle:
            return f"Circle(center={self.center}, r={self.radius:.6f})"
        else:
            return f"Arc(center={self.center}, r={self.radius:.6f})"


@dataclass
class Sketch:
    """Represents a 2D sketch on a plane"""
    name: str
    plane: str  # "Front", "Top", "Right", or "Face"
    plane_type: int  # 0 = standard plane, 1 = face reference
    segments: List[Segment]
    plane_origin: Point3D
    plane_normal: Point3D
    region_count: int
    contour_count: int
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Sketch':
        """Create Sketch from dictionary"""
        return cls(
            name=data['Name'],
            plane=data['Plane'],
            plane_type=data.get('PlaneType', 0),
            segments=[Segment.from_dict(seg) for seg in data['Segments']],
            plane_origin=Point3D.from_dict(data['PlaneOrigin']),
            plane_normal=Point3D.from_dict(data['PlaneNormal']),
            region_count=data.get('RegionCount', 0),
            contour_count=data.get('ContourCount', 0)
        )
    
    def get_profile_segments(self) -> List[Segment]:
        """
        Get only the segments that define the actual profile
        (filters out construction geometry)
        """
        return [seg for seg in self.segments if not seg.is_construction]
    
    def is_standard_plane(self) -> bool:
        """Check if sketch is on a standard reference plane"""
        return self.plane_type == 0
    
    def is_face_plane(self) -> bool:
        """Check if sketch is on an existing face"""
        return self.plane_type == 1
    
    def __repr__(self) -> str:
        return (f"Sketch(name='{self.name}', plane='{self.plane}', "
                f"segments={len(self.segments)})")


@dataclass
class Operation:
    """Represents a CAD operation (Extrude or Cut)"""
    type: str  # "Extrude" or "Cut"
    sketch_name: str  # Reference to sketch by name
    depth1: float  # Primary extrusion/cut depth
    depth2: float  # Secondary depth (for bidirectional)
    end_condition1: str  # "Blind", "MidPlane", "ThroughAll"
    end_condition2: str
    from_condition: str  # "SketchPlane", etc.
    from_offset: float
    reverse_offset: bool
    reverse_direction: bool  # Reverse extrusion direction
    flip: bool
    feature_name: str  # Unique identifier for this operation
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'Operation':
        """Create Operation from dictionary"""
        return cls(
            type=data['Type'],
            sketch_name=data['Sketch'],
            depth1=data['Depth1'],
            depth2=data.get('Depth2', 0.0),
            end_condition1=data['EndCondition1'],
            end_condition2=data.get('EndCondition2', 'Blind'),
            from_condition=data.get('FromCondition', 'SketchPlane'),
            from_offset=data.get('FromOffset', 0.0),
            reverse_offset=data.get('ReverseOffset', False),
            reverse_direction=data.get('ReverseDirection', False),
            flip=data.get('Flip', False),
            feature_name=data['FeatureName']
        )
    
    def is_extrude(self) -> bool:
        """Check if operation is an extrude"""
        return self.type == "Extrude"
    
    def is_cut(self) -> bool:
        """Check if operation is a cut"""
        return self.type == "Cut"
    
    def is_blind(self) -> bool:
        """Check if using blind end condition"""
        return self.end_condition1 == "Blind"
    
    def is_midplane(self) -> bool:
        """Check if using midplane end condition"""
        return self.end_condition1 == "MidPlane"
    
    def is_through_all(self) -> bool:
        """Check if using through-all end condition"""
        return self.end_condition1 == "ThroughAll"
    
    def __repr__(self) -> str:
        return (f"Operation(type='{self.type}', sketch='{self.sketch_name}', "
                f"depth={self.depth1:.6f}, condition='{self.end_condition1}')")


@dataclass
class CADSequence:
    """Represents a complete sequence of sketches and operations"""
    sketches: List[Sketch]
    operations: List[Operation]
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'CADSequence':
        """Create CADSequence from dictionary"""
        return cls(
            sketches=[Sketch.from_dict(s) for s in data.get('Sketches', [])],
            operations=[Operation.from_dict(o) for o in data.get('Operations', [])]
        )
    
    @classmethod
    def from_json_file(cls, filepath: str) -> 'CADSequence':
        """Load CAD sequence from JSON file"""
        path = Path(filepath)
        if not path.exists():
            raise FileNotFoundError(f"JSON file not found: {filepath}")
        
        with open(path, 'r') as f:
            data = json.load(f)
        
        return cls.from_dict(data)
    
    def get_sketch_by_name(self, name: str) -> Optional[Sketch]:
        """Find a sketch by its name"""
        for sketch in self.sketches:
            if sketch.name == name:
                return sketch
        return None
    
    def validate(self) -> List[str]:
        """
        Validate the sequence and return list of issues.
        Uses centralized validation module.
        Returns empty list if valid.
        """
        from core.validation import validate_sequence
        return validate_sequence(self)
    
    def __repr__(self) -> str:
        return (f"CADSequence(sketches={len(self.sketches)}, "
                f"operations={len(self.operations)})")


def load_cad_sequence(filepath: str) -> CADSequence:
    """
    Convenience function to load a CAD sequence from JSON file
    
    Args:
        filepath: Path to JSON file
        
    Returns:
        CADSequence object
        
    Raises:
        FileNotFoundError: If file doesn't exist
        json.JSONDecodeError: If file is not valid JSON
    """
    return CADSequence.from_json_file(filepath)
