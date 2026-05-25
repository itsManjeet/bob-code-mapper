# Code Index

A C/C++ source code mapping tool that generates fast-lookup markdown indexes for Bob Shell.

## What is this?

Code Index creates `.bob/source-index/` directories that mirror your C/C++ source tree. Each source file gets a corresponding `.md` file listing its top-level declarations (functions, classes, structs, enums, typedefs). This enables fast symbol lookup without repeatedly scanning large codebases.

## Installation

Install via URL (requires curl or wget):

```bash
curl -fsSL https://raw.githubusercontent.com/itsmanjeet/codeindex/main/install.sh | sh
```

Or manually:

```bash
git clone https://github.com/itsmanjeet/codeindex.git
cd codeindex
./install.sh
```

## Requirements

- Python 3.6+
- Clang compiler
- Bob Shell

## Usage with Bob Shell

### Generate source mapping

Use the `/index` slash command:

```
/index
```

Or specify a path:

```
/index path/to/project
```

This creates `.bob/source-index/` with one `.md` file per C/C++ source file.

### Search the mapping

Use the `/quicksearch` slash command to search:

```
/quicksearch function|variable that is|do something
```

Bob will prefer `.bob/source-index/` over recursive file searches when available.

## Output Structure

```
project/
├── src/
│   ├── main.cpp
│   └── utils.cpp
└── .bob/
    └── source-index/
        └── src/
            ├── main.cpp.md
            └── utils.cpp.md
```
