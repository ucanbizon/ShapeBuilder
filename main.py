"""
ShapeBuilder - Main entry point
Build and visualize 3D CAD models from JSON sequence files.
"""

import sys
import argparse
import logging

from core.parser import CADSequence
from core.model import ShapeBuilder
from core.display import visualize_shape


def build_and_visualize(
    json_path: str,
    debug: bool = False
) -> None:
    """
    Build a 3D model from a CAD sequence JSON file and visualize it.

    Args:
        json_path: Path to the JSON file
        debug: Enable debug logging
    """
    log_level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(level=log_level, format='%(levelname)s - %(message)s')
    logger = logging.getLogger(__name__)

    logger.info(f"\n{'='*70}")
    logger.info(f"ShapeBuilder - Building 3D Model")
    logger.info(f"{'='*70}")
    logger.info(f"Input file: {json_path}\n")

    try:
        logger.info("Loading CAD sequence...")
        sequence = CADSequence.from_json_file(json_path)
        logger.info(f"  ✓ Loaded {len(sequence.sketches)} sketches")
        logger.info(f"  ✓ Loaded {len(sequence.operations)} operations")

        issues = sequence.validate()
        if issues:
            logger.warning("\n⚠ Validation warnings:")
            for issue in issues:
                logger.warning(f"  - {issue}")
    except FileNotFoundError:
        logger.error(f"✗ Error: File not found: {json_path}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"✗ Error loading file: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    logger.info("\nBuilding model...")
    try:
        builder = ShapeBuilder()
        solid = builder.build_from_sequence(sequence)

        logger.info(f"\n✓ Model built successfully!")
        logger.info(f"  Sketches processed: {len(builder.sketch_faces)}/{len(sequence.sketches)}")
        logger.info(f"  Operations completed: {len(sequence.operations)}")

        logger.info("\nOpening 3D viewer...")
        visualize_shape(
            shape=solid,
            title="ShapeBuilder - Final Model"
        )

    except Exception as e:
        logger.error(f"\n✗ Model building failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """Main entry point with argument parsing."""
    parser = argparse.ArgumentParser(description='Build and visualize 3D CAD models from JSON')
    parser.add_argument('json_file', help='JSON sequence file')
    parser.add_argument('--debug', '-d', action='store_true', help='Enable debug logging')

    args = parser.parse_args()

    # Resolve file path - check data/ folder if needed
    json_path = args.json_file if '/' in args.json_file or '\\' in args.json_file else f"data/{args.json_file}"
    if not json_path.endswith('.json'):
        json_path += '.json'

    # Build and visualize
    build_and_visualize(
        json_path=json_path,
        debug=args.debug
    )


if __name__ == '__main__':
    main()
