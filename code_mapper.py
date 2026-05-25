#!/usr/bin/env python3
"""
Code Mapper - Generate index files from C/C++ source code using Clang AST

This script reads compile_commands.json, processes C/C++ files using clang's
AST dump, and generates markdown index files with global declarations.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import List, Dict, Any, Optional


class CodeMapper:
    def __init__(self, project_root: str, compile_commands_path: str):
        """
        Initialize the CodeMapper.

        Args:
            project_root: Root directory of the project
            compile_commands_path: Path to compile_commands.json
        """
        self.project_root = Path(project_root).resolve()
        self.compile_commands_path = Path(compile_commands_path).resolve()
        self.index_dir = self.project_root / ".bob" / "source-index"

    def read_compile_commands(self) -> List[Dict[str, Any]]:
        """Read and parse compile_commands.json."""
        try:
            with open(self.compile_commands_path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"Error: compile_commands.json not found at {self.compile_commands_path}")
            sys.exit(1)
        except json.JSONDecodeError as e:
            print(f"Error: Invalid JSON in compile_commands.json: {e}")
            sys.exit(1)

    def get_source_files(self, compile_commands: List[Dict[str, Any]]) -> List[str]:
        """Extract C/C++ source files from compile commands."""
        source_files = []
        for entry in compile_commands:
            file_path = entry.get('file', '')
            if file_path and (file_path.endswith(('.c', '.cpp', '.cc', '.cxx', '.C'))):
                source_files.append(file_path)
        return source_files

    def run_clang_ast_dump(self, source_file: str, compile_args: List[str], working_dir: str = None) -> Optional[Dict[str, Any]]:
        """
        Run clang AST dump for a source file.

        Args:
            source_file: Path to the source file (can be relative to working_dir)
            compile_args: Compilation arguments from compile_commands.json
            working_dir: Working directory for the command (from compile_commands.json)

        Returns:
            Parsed AST as dictionary or None on failure
        """
        try:
            # Build clang command with AST dump in JSON format
            cmd = [
                'clang',
                '-Xclang', '-ast-dump=json',
                '-fsyntax-only',
                '-Wno-unknown-warning-option',
                '-Wno-error=unknown-warning-option',
                '-Wno-error'
            ]

            # Add compilation flags (filter out output-related and build-system flags)
            skip_next = False
            for i, arg in enumerate(compile_args):
                if skip_next:
                    skip_next = False
                    continue

                # Skip output files
                if arg.startswith('-o'):
                    continue

                # Skip -c flag (compile without linking) - conflicts with -fsyntax-only
                if arg == '-c':
                    continue

                # Skip dependency generation flags and their arguments
                if arg in ['-MF', '-MT', '-MQ']:
                    skip_next = True
                    continue
                if arg in ['-MD', '-MMD']:
                    continue

                # Skip arguments that look like build artifacts
                if arg.endswith(('.o', '.o.d', '.a', '.so')):
                    continue

                cmd.append(arg)

            cmd.append(source_file)

            print(f"Processing: {source_file}")
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=60,
                cwd=working_dir
            )

            if result.returncode != 0:
                # Only show first line of error to reduce noise
                error_lines = result.stderr.split('\n')
                first_error = error_lines[0] if error_lines else 'Unknown error'
                print(f"Warning: clang failed for {source_file}: {first_error}")
                return None

            stdout = result.stdout.lstrip()
            json_start = stdout.find('{')

            if json_start == -1:
                print(f"Warning: No JSON AST found for {source_file}")
                return None

            decoder = json.JSONDecoder()
            ast_data, _ = decoder.raw_decode(stdout[json_start:])
            return ast_data

        except subprocess.TimeoutExpired:
            print(f"Warning: Timeout processing {source_file}")
            return None
        except json.JSONDecodeError as e:
            print(f"Warning: Failed to parse AST JSON for {source_file}: {e}")
            return None
        except Exception as e:
            print(f"Warning: Error processing {source_file}: {e}")
            return None

    def extract_comments_from_source(self, source_file: str, line_number: int) -> Optional[str]:
        """
        Extract comment block before a declaration by reading source file.

        Args:
            source_file: Path to the source file
            line_number: Line number of the declaration

        Returns:
            Comment text or None
        """
        try:
            with open(source_file, 'r') as f:
                lines = f.readlines()

            # Look backwards from the declaration line for comments
            comment_lines = []
            i = line_number - 2  # Start from line before declaration (0-indexed)

            # Skip empty lines
            while i >= 0 and lines[i].strip() == '':
                i -= 1

            # Check for block comment (/** ... */)
            if i >= 0 and lines[i].strip().endswith('*/'):
                # Found end of block comment, collect all lines
                while i >= 0:
                    line = lines[i].strip()
                    comment_lines.insert(0, line)
                    if line.startswith('/**') or line.startswith('/*'):
                        break
                    i -= 1

                # Clean up comment markers
                if comment_lines:
                    # Remove /** and */ markers
                    cleaned = []
                    for line in comment_lines:
                        line = line.strip()
                        if line.startswith('/**'):
                            line = line[3:].strip()
                        elif line.startswith('/*'):
                            line = line[2:].strip()
                        elif line.endswith('*/'):
                            line = line[:-2].strip()
                        if line.startswith('*'):
                            line = line[1:].strip()
                        if line:
                            cleaned.append(line)
                    return ' '.join(cleaned) if cleaned else None

            # Check for single-line comment (//)
            elif i >= 0 and lines[i].strip().startswith('//'):
                while i >= 0 and lines[i].strip().startswith('//'):
                    comment_lines.insert(0, lines[i].strip()[2:].strip())
                    i -= 1
                return ' '.join(comment_lines) if comment_lines else None

            return None

        except Exception as e:
            return None

    def extract_global_declarations(self, ast: Dict[str, Any], source_file: str) -> List[Dict[str, Any]]:
        """
        Extract global declarations from AST.

        Args:
            ast: Parsed AST dictionary
            source_file: Path to the source file

        Returns:
            List of global declarations with metadata
        """
        declarations = []

        def is_from_source_file(node: Dict[str, Any]) -> bool:
            """Check if a node is from the source file we're processing."""
            loc = node.get('loc', {})
            if not loc:
                return False

            # Must have a line number
            line = loc.get('line')
            if not line:
                return False

            # Check if there's a file path in loc
            loc_file = loc.get('file', '')

            # If no file path in loc, check range
            if not loc_file:
                range_info = node.get('range', {})
                if range_info:
                    begin = range_info.get('begin', {})
                    loc_file = begin.get('file', '')

            # If still no file path, check if it has a definition/body
            # System declarations without file paths typically don't have bodies
            if not loc_file:
                kind = node.get('kind', '')

                # For functions, check if it has a body (inner nodes with CompoundStmt)
                if kind == 'FunctionDecl':
                    inner = node.get('inner', [])
                    has_body = any(child.get('kind') == 'CompoundStmt' for child in inner)
                    return has_body

                # For variables, check if it has an initializer
                elif kind == 'VarDecl':
                    return 'init' in node

                return False

            # If file path exists, verify it matches our source file
            source_basename = os.path.basename(source_file)
            loc_basename = os.path.basename(loc_file)
            return loc_basename == source_basename

        def get_location_info(node: Dict[str, Any]) -> Optional[Dict[str, Any]]:
            """Extract location information from AST node."""
            loc = node.get('loc', {})
            if not loc:
                return None

            # Get line number - must have this
            line = loc.get('line')
            if not line:
                return None

            file_path = loc.get('file', '')

            return {
                'line': line,
                'col': loc.get('col'),
                'file': file_path or source_file
            }

        def get_range_info(node: Dict[str, Any]) -> Optional[Dict[str, int]]:
            """Extract range information (start and end lines) from AST node."""
            range_info = node.get('range', {})
            if not range_info:
                return None

            begin = range_info.get('begin', {})
            end = range_info.get('end', {})

            # Try to get line numbers from range
            begin_line = begin.get('line')
            end_line = end.get('line')

            # If range doesn't have line info, try to get from loc and inner nodes
            if not begin_line:
                loc = node.get('loc', {})
                begin_line = loc.get('line')

            if not end_line:
                # For functions, try to find the last line from the body
                inner = node.get('inner', [])
                if inner:
                    # Get the last child's location
                    last_child = inner[-1]
                    last_loc = last_child.get('loc', {})
                    end_line = last_loc.get('line')

                    # If still no end line, try range of last child
                    if not end_line:
                        last_range = last_child.get('range', {})
                        last_end = last_range.get('end', {})
                        end_line = last_end.get('line')

                # If still no end line, use begin line
                if not end_line:
                    end_line = begin_line

            if begin_line and end_line:
                return {'start': begin_line, 'end': end_line}
            return None

        def get_function_signature(node: Dict[str, Any]) -> str:
            """Generate function signature from AST node."""
            name = node.get('name', 'unknown')
            type_info = node.get('type', {})

            if isinstance(type_info, dict):
                qual_type = type_info.get('qualType', '')
            else:
                qual_type = str(type_info)

            return f"{qual_type} {name}"

        def get_variable_signature(node: Dict[str, Any]) -> str:
            """Generate variable signature from AST node."""
            name = node.get('name', 'unknown')
            type_info = node.get('type', {})

            if isinstance(type_info, dict):
                qual_type = type_info.get('qualType', '')
            else:
                qual_type = str(type_info)

            storage_class = node.get('storageClass', '')
            if storage_class:
                return f"{storage_class} {qual_type} {name}"
            return f"{qual_type} {name}"

        def traverse_ast(node: Dict[str, Any]):
            """Recursively traverse AST to find global declarations."""
            if not isinstance(node, dict):
                return

            kind = node.get('kind', '')

            # Check if this node is from our source file
            if is_from_source_file(node):
                loc_info = get_location_info(node)
                range_info = get_range_info(node)

                if loc_info and range_info:
                    # Function declarations
                    if kind == 'FunctionDecl':
                        # Skip implicit declarations
                        if not node.get('isImplicit', False):
                            signature = get_function_signature(node)
                            comment = self.extract_comments_from_source(source_file, range_info['start'])
                            declarations.append({
                                'type': 'function',
                                'signature': signature,
                                'start_line': range_info['start'],
                                'end_line': range_info['end'],
                                'name': node.get('name', 'unknown'),
                                'comment': comment
                            })

                    # Variable declarations (global variables and constants)
                    elif kind == 'VarDecl':
                        # Skip implicit declarations
                        if not node.get('isImplicit', False):
                            signature = get_variable_signature(node)
                            comment = self.extract_comments_from_source(source_file, range_info['start'])
                            declarations.append({
                                'type': 'variable',
                                'signature': signature,
                                'start_line': range_info['start'],
                                'end_line': range_info['end'],
                                'name': node.get('name', 'unknown'),
                                'comment': comment
                            })

            # Traverse children
            for child in node.get('inner', []):
                traverse_ast(child)

        # Start traversal from root
        traverse_ast(ast)
        return declarations

    def generate_index_markdown(self, source_file: str, declarations: List[Dict[str, Any]]) -> str:
        """
        Generate LLM-friendly markdown content for index file.

        Args:
            source_file: Path to the source file
            declarations: List of global declarations

        Returns:
            Markdown content as string optimized for LLM consumption
        """
        relative_path = os.path.relpath(source_file, self.project_root)

        lines = [
            f"# Code Index: {relative_path}",
            "",
            "## Metadata",
            f"- **File**: `{relative_path}`",
            f"- **Total Declarations**: {len(declarations)}",
            f"- **Functions**: {len([d for d in declarations if d['type'] == 'function'])}",
            f"- **Variables**: {len([d for d in declarations if d['type'] == 'variable'])}",
            "",
            "---",
            ""
        ]

        if not declarations:
            lines.append("*No global declarations found.*")
            return "\n".join(lines)

        # Group by type
        functions = [d for d in declarations if d['type'] == 'function']
        variables = [d for d in declarations if d['type'] == 'variable']

        if functions:
            lines.append("## Functions")
            lines.append("")
            lines.append("| Name | Location | Signature | Description |")
            lines.append("|------|----------|-----------|-------------|")
            for func in sorted(functions, key=lambda x: x['start_line']):
                location = f"{relative_path}:{func['start_line']}:{func['end_line']}"
                name = func['name']
                signature = func['signature'].replace('|', '\\|')
                comment = func.get('comment', '').replace('|', '\\|') if func.get('comment') else '-'
                lines.append(f"| `{name}` | `{location}` | `{signature}` | {comment} |")
            lines.append("")

        if variables:
            lines.append("## Global Variables")
            lines.append("")
            lines.append("| Name | Location | Type | Description |")
            lines.append("|------|----------|------|-------------|")
            for var in sorted(variables, key=lambda x: x['start_line']):
                location = f"{relative_path}:{var['start_line']}:{var['end_line']}"
                name = var['name']
                signature = var['signature'].replace('|', '\\|')
                comment = var.get('comment', '').replace('|', '\\|') if var.get('comment') else '-'
                lines.append(f"| `{name}` | `{location}` | `{signature}` | {comment} |")
            lines.append("")

        return "\n".join(lines)

    def save_index_file(self, source_file: str, markdown_content: str):
        """
        Save index markdown file.

        Args:
            source_file: Path to the source file
            markdown_content: Markdown content to save
        """
        # Calculate relative path from project root
        relative_path = os.path.relpath(source_file, self.project_root)

        # Create output path: .bob/source-index/<relative-path>.md
        output_path = self.index_dir / f"{relative_path}.md"

        # Create parent directories
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # Write markdown file
        with open(output_path, 'w') as f:
            f.write(markdown_content)

        print(f"Generated: {output_path}")

    def process_all_files(self):
        """Main processing function."""
        print(f"Reading compile commands from: {self.compile_commands_path}")
        compile_commands = self.read_compile_commands()

        print(f"Found {len(compile_commands)} compilation entries")
        source_files = self.get_source_files(compile_commands)
        print(f"Found {len(source_files)} C/C++ source files")

        if not source_files:
            print("No C/C++ source files found in compile_commands.json")
            return

        # Create index directory
        self.index_dir.mkdir(parents=True, exist_ok=True)

        # Process each source file
        processed = 0
        failed = 0

        for entry in compile_commands:
            source_file = entry.get('file', '')
            if not source_file or not source_file.endswith(('.c', '.cpp', '.cc', '.cxx', '.C')):
                continue

            # Skip subprojects and external dependencies
            if 'subprojects/' in source_file or '/subprojects/' in source_file:
                continue

            # Resolve source file path relative to the directory in compile_commands
            directory = entry.get('directory', '')
            if directory and not os.path.isabs(source_file):
                source_file = os.path.join(directory, source_file)

            # Normalize the path
            source_file = os.path.normpath(source_file)

            # Get compilation arguments
            command = entry.get('command', '')
            if command:
                compile_args = command.split()[1:]  # Skip compiler name
            else:
                arguments = entry.get('arguments', [])
                compile_args = arguments[1:] if arguments else []  # Skip compiler name

            # Run AST dump with working directory
            ast = self.run_clang_ast_dump(source_file, compile_args, directory)

            if ast is None:
                failed += 1
                continue

            # Extract declarations (use absolute path for file operations)
            abs_source_file = os.path.join(directory, source_file) if directory and not os.path.isabs(source_file) else source_file
            declarations = self.extract_global_declarations(ast, abs_source_file)

            # Generate and save index
            markdown = self.generate_index_markdown(source_file, declarations)
            self.save_index_file(source_file, markdown)

            processed += 1

        print("\n" + "="*60)
        print(f"Processing complete!")
        print(f"Successfully processed: {processed} files")
        print(f"Failed: {failed} files")
        print(f"Index files saved to: {self.index_dir}")
        print("="*60)


def process_single_file(source_file: str):
    """Process a single source file without compile_commands.json."""
    source_path = Path(source_file).resolve()

    if not source_path.exists():
        print(f"Error: File not found: {source_file}")
        sys.exit(1)

    if not str(source_path).endswith(('.c', '.cpp', '.cc', '.cxx', '.C')):
        print(f"Error: File must be a C/C++ source file (.c, .cpp, .cc, .cxx, .C)")
        sys.exit(1)

    print(f"Processing single file: {source_path}")

    # Run clang AST dump with minimal flags
    try:
        cmd = ['clang', '-Xclang', '-ast-dump=json', '-fsyntax-only', str(source_path)]

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=60
        )

        if result.returncode != 0:
            print(f"Error: clang failed: {result.stderr}")
            sys.exit(1)

        ast = json.loads(result.stdout)

    except subprocess.TimeoutExpired:
        print(f"Error: Timeout processing file")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"Error: Failed to parse AST JSON: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

    # Create a temporary mapper instance for extraction
    project_root = source_path.parent
    mapper = CodeMapper(str(project_root), "")

    # Extract declarations
    declarations = mapper.extract_global_declarations(ast, str(source_path))

    # Generate LLM-friendly markdown
    markdown_lines = [
        f"# Code Index: {source_path.name}",
        "",
        "## Metadata",
        f"- **File**: `{source_path}`",
        f"- **Total Declarations**: {len(declarations)}",
        f"- **Functions**: {len([d for d in declarations if d['type'] == 'function'])}",
        f"- **Variables**: {len([d for d in declarations if d['type'] == 'variable'])}",
        "",
        "---",
        ""
    ]

    if not declarations:
        markdown_lines.append("*No global declarations found.*")
    else:
        # Group by type
        functions = [d for d in declarations if d['type'] == 'function']
        variables = [d for d in declarations if d['type'] == 'variable']

        if functions:
            markdown_lines.append("## Functions")
            markdown_lines.append("")
            markdown_lines.append("| Name | Location | Signature | Description |")
            markdown_lines.append("|------|----------|-----------|-------------|")
            for func in sorted(functions, key=lambda x: x['start_line']):
                location = f"{source_path.name}:{func['start_line']}:{func['end_line']}"
                name = func['name']
                signature = func['signature'].replace('|', '\\|')
                comment = func.get('comment', '').replace('|', '\\|') if func.get('comment') else '-'
                markdown_lines.append(f"| `{name}` | `{location}` | `{signature}` | {comment} |")
            markdown_lines.append("")

        if variables:
            markdown_lines.append("## Global Variables")
            markdown_lines.append("")
            markdown_lines.append("| Name | Location | Type | Description |")
            markdown_lines.append("|------|----------|------|-------------|")
            for var in sorted(variables, key=lambda x: x['start_line']):
                location = f"{source_path.name}:{var['start_line']}:{var['end_line']}"
                name = var['name']
                signature = var['signature'].replace('|', '\\|')
                comment = var.get('comment', '').replace('|', '\\|') if var.get('comment') else '-'
                markdown_lines.append(f"| `{name}` | `{location}` | `{signature}` | {comment} |")
            markdown_lines.append("")

    markdown_content = "\n".join(markdown_lines)

    # Save to <filename>.md
    output_path = source_path.with_suffix(source_path.suffix + '.md')
    with open(output_path, 'w') as f:
        f.write(markdown_content)

    print(f"\n{'='*60}")
    print(f"Successfully generated: {output_path}")
    print(f"Found {len(declarations)} declarations")
    print(f"{'='*60}")


def main():
    """Main entry point."""
    # Check if a single file is provided
    if len(sys.argv) > 1:
        arg = sys.argv[1]

        # Check if it's a C/C++ source file
        if arg.endswith(('.c', '.cpp', '.cc', '.cxx', '.C')):
            process_single_file(arg)
            return

        # Otherwise treat as project root
        project_root = arg
    else:
        project_root = os.getcwd()

    compile_commands_path = os.path.join(project_root, 'build', 'compile_commands.json')

    if not os.path.exists(compile_commands_path):
        print(f"Error: compile_commands.json not found at {compile_commands_path}")
        print("\nUsage:")
        print("  python code_mapper.py [project_root]  - Process all files from compile_commands.json")
        print("  python code_mapper.py <file.c|cpp>    - Process a single source file")
        print("\nExamples:")
        print("  python code_mapper.py                 - Process current directory")
        print("  python code_mapper.py /path/to/project")
        print("  python code_mapper.py main.cpp        - Generate main.cpp.md")
        sys.exit(1)

    # Create and run mapper
    mapper = CodeMapper(project_root, compile_commands_path)
    mapper.process_all_files()


if __name__ == '__main__':
    main()
