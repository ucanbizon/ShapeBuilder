# ShapeBuilder

Build and visualize 3D CAD models from JSON sequence files using OpenCascade.

## Features

- Parse CAD sequences from JSON files
- Build 3D solid models from sketches and operations
- Support for:
  - Line, arc, and circle segments
  - Extrude and revolve operations
  - Multiple sketch planes
- Interactive 3D visualization
- Validation and error checking


### Prerequisites

- **Miniconda or Anaconda**
- **Python 3.13.5** (recommended)

**Important:** This project requires `pythonocc-core` which has compatibility issues with Python 3.14+ and pip installations. I strongly recommend using Miniconda with Python 3.13.5.

### Setup with Miniconda

1. **Install Miniconda** (if not already installed):
   - Download from: https://docs.conda.io/en/latest/miniconda.html
   - Follow the installation instructions for your OS

2. **Create a conda environment with Python 3.13.5:**
   ```bash
   conda create -n shapebuilder python=3.13.5
   ```

3. **Activate the environment:**
   ```bash
   conda activate shapebuilder
   ```

4. **Install pythonocc-core via conda:**
   ```bash
   conda install -c conda-forge pythonocc-core
   ```

   **Note:** Installing from conda-forge is crucial as pip installations often fail or have compatibility issues.

5. **Verify installation:**
   ```bash
   python -c "from OCC.Core.gp import gp_Pnt; print('pythonocc-core installed successfully!')"
   ```

### Quick Setup (Alternative)

Use the provided environment file:

```bash
conda env create -f environment.yml
conda activate shapebuilder
```


### Activate Environment

Always activate the conda environment before running:
```bash
conda activate shapebuilder
```

### Basic Usage

Run the main script with a JSON file:

```bash
python main.py data/seq1.json
```

Or simply provide the filename (will automatically look in `data/` folder):

```bash
python main.py seq1
```

### Command Line Options

```bash
python main.py <json_file> [options]

Arguments:
  json_file          Path to JSON sequence file (or just filename from data/)

Options:
  --debug, -d        Enable debug logging (shows detailed step-by-step processing)
  --help, -h         Show help message
```

### Examples

```bash
# Run with example file
python main.py seq1

# Run with full path
python main.py data/seq2.json

# Run with debug output
python main.py seq3 --debug

# Try other examples
python main.py nseq1
python main.py nseq2
```

## Project Structure

```
ShapeBuilder/
├── main.py              # Main entry point
├── README.md            # This file
├── requirements.txt     # Python dependencies (for reference)
├── environment.yml      # Conda environment specification
├── core/                # Core modules
│   ├── __init__.py
│   ├── config.py        # Configuration settings
│   ├── parser.py        # JSON parsing
│   ├── model.py         # Model building
│   ├── geometry.py      # Geometric primitives
│   ├── operations.py    # CAD operations (extrude, revolve)
│   ├── utils.py         # Utility functions
│   ├── display.py       # 3D visualization
│   └── validation.py    # Data validation
├── data/                # Example JSON files
│   ├── seq1.json
│   ├── seq2.json
│   ├── seq3.json
│   ├── nseq1.json
│   ├── nseq2.json
│   └── grabcad_*.json
└── tests/               # Test files
```

## JSON Format

The input JSON files define CAD sequences with sketches and operations:

```json
{
  "sketches": [
    {
      "id": "sketch_0",
      "plane": {
        "origin": [0.0, 0.0, 0.0],
        "x_axis": [1.0, 0.0, 0.0],
        "y_axis": [0.0, 1.0, 0.0]
      },
      "segments": [
        {
          "type": "line",
          "start": [0.0, 0.0, 0.0],
          "end": [10.0, 0.0, 0.0]
        }
      ]
    }
  ],
  "operations": [
    {
      "type": "extrude",
      "sketch_id": "sketch_0",
      "distance": 5.0
    }
  ]
}
```

## Example Output

When you run the program, you'll see:

1. **Console output** with build progress and validation
2. **3D viewer window** showing the generated model (interactive - you can rotate, zoom, pan)

### Viewer Controls

- **Left mouse button:** Rotate
- **Middle mouse button:** Pan
- **Right mouse button:** Zoom
- **Mouse wheel:** Zoom
- **F key:** Fit all


### Import errors with OCC

If you get import errors for `OCC`, make sure you:
1. Activated the conda environment: `conda activate shapebuilder`
2. Installed via conda-forge: `conda install -c conda-forge pythonocc-core`
3. Using Python 3.13.5 (not 3.14+)

### Check your Python version

```bash
python --version
# Should show: Python 3.13.5
```

### Blank display window

If the 3D viewer shows a blank white screen:
- Click and drag on the window to trigger a redraw
- This is a known issue with pythonocc-core on some systems

### Starting fresh

If you encounter issues, recreate the environment:
```bash
conda deactivate
conda env remove -n shapebuilder
conda create -n shapebuilder python=3.13.5
conda activate shapebuilder
conda install -c conda-forge pythonocc-core
```

## Environment Management

### List conda environments
```bash
conda env list
```

### Deactivate environment
```bash
conda deactivate
```

### Export environment (for sharing)
```bash
conda env export > environment.yml
```

### Create from exported environment
```bash
conda env create -f environment.yml
```

