#!/bin/sh
set -eu

BOB_DIR="${HOME}/.bob"
COMMANDS_DIR="${BOB_DIR}/commands/"

mkdir -p "${COMMANDS_DIR}" "${COMMANDS_DIR}"

# Download code_mapper.py
if [ -f code_mapper.py ]; then
    echo "code_mapper.py already exists, skipping download."
    install -m 755 code_mapper.py "${COMMANDS_DIR}/code_mapper.py"
else
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL -o "${COMMANDS_DIR}/code_mapper.py" \
            "https://raw.githubusercontent.com/itsmanjeet/bob-code-mapper-skill/main/code_mapper.py"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "${COMMANDS_DIR}/code_mapper.py" \
            "https://raw.githubusercontent.com/itsmanjeet/bob-code-mapper-skill/main/code_mapper.py"
    else
        printf 'Error: curl or wget required\n' >&2
        exit 1
    fi
fi

chmod +x "${COMMANDS_DIR}/code_mapper.py"

cat > "${COMMANDS_DIR}/index.md" <<'EOF'
---
description: Create C/C++ source mapping
argument-hint: <source-path>
---
Create source mapping under `.bob/source-index/` using `~/.bob/commands/code_mapper.py $1`. If no source-path is provided, the current directory is used.
This command might take some time, so run it in background, do not monitor output or wait till script finish.
EOF

cat > "${COMMANDS_DIR}/quicksearch.md" <<'EOF'
---
description: Use .bob/source-index to quickly inspect mapped C and C++ source code.
---
grep user query hints in .bob/source-index/***/*.md to quickly search from source file functions indices. these files contains index table in format
<function-name> <file-path:start-line:end-line> <function-signature> <description>

**Target is to not read full files only portions and save tokens and do silent work.**
EOF

printf '%s\n' "Installed:"
printf '  %s\n' "${COMMANDS_DIR}/code_mapper.py"
printf '  %s\n' "${COMMANDS_DIR}/index.md"
printf '  %s\n' "${COMMANDS_DIR}/quicksearch.md"
