# Code Mapper

A Python tool for generating code index files from C/C++ source code using Clang's AST (Abstract Syntax Tree) dump.

## Features

- 📝 Extracts global declarations (functions, variables, constants) from C/C++ files
- 📍 Provides precise location information (file:start_line:end_line)
- 💬 Extracts and includes documentation comments
- 📊 Generates LLM-friendly markdown tables
- 🔧 Supports both single file and project-wide processing
- 🎯 Filters out system headers and includes

## Requirements

- Python 3.6+
- Clang compiler with AST dump support

## Installation

```bash
# Clone or download code_mapper.py
chmod +x code_mapper.py
```

## Usage

### Process a Single File

```bash
python code_mapper.py <source_file.c|cpp>
```

**Example:**
```bash
python code_mapper.py main.c
# Creates: main.c.md
```

### Process All Files from compile_commands.json

```bash
python code_mapper.py [project_root]
```

**Example:**
```bash
python code_mapper.py /path/to/project
# Creates: /path/to/project/.bob/source-index/<relative-path>.md for each file
```

## Output Format

The tool generates markdown files with:

### Metadata Section
- File path
- Total declarations count
- Functions count
- Variables count

### Functions Table
| Name | Location | Signature | Description |
|------|----------|-----------|-------------|
| `function_name` | `file.c:10:25` | `int (const char *)` | Function description |

### Variables Table
| Name | Location | Type | Description |
|------|----------|------|-------------|
| `var_name` | `file.c:5:5` | `const int` | Variable description |

## Comment Extraction

The tool automatically extracts documentation comments:

- **Block comments**: `/** ... */`
- **Single-line comments**: `//`

Comments are cleaned and displayed in the Description column.

## Example

**Input (main.c):**
```c
/**
 * Initialize the application
 * Returns 0 on success, -1 on failure
 */
int initialize_app(const char* config_path) {
    // implementation
}

// Global counter
int global_counter = 0;
```

**Output (main.c.md):**
```markdown
## Functions

| Name | Location | Signature | Description |
|------|----------|-----------|-------------|
| `initialize_app` | `main.c:5:8` | `int (const char *)` | Initialize the application Returns 0 on success, -1 on failure |

## Global Variables

| Name | Location | Type | Description |
|------|----------|------|-------------|
| `global_counter` | `main.c:10:10` | `int` | Global counter |
```

## Project Structure

When processing with `compile_commands.json`:
```
project/
├── compile_commands.json
├── src/
│   ├── main.c
│   └── utils.c
└── .bob/
    └── source-index/
        ├── src/
        │   ├── main.c.md
        │   └── utils.c.md
```

## License

MIT License
