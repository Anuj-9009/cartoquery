#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PLUGIN_SRC="${REPO_ROOT}/qgis_plugin/cartoquery_qgis"

for QGIS_BASE in \
  "${HOME}/Library/Application Support/QGIS/QGIS3/profiles/default" \
  "${HOME}/Library/Application Support/QGIS/QGIS4/profiles/default"; do
  # Always configure QGIS3 default profile; configure QGIS4 only if directory already exists
  if [[ "${QGIS_BASE}" == *"QGIS4"* ]] && [[ ! -d "${HOME}/Library/Application Support/QGIS/QGIS4" ]]; then
    continue
  fi

  PLUGINS_DIR="${QGIS_BASE}/python/plugins"
  INI_DIR="${QGIS_BASE}/QGIS"
  mkdir -p "${PLUGINS_DIR}" "${INI_DIR}"

  ln -sfn "${PLUGIN_SRC}" "${PLUGINS_DIR}/cartoquery_qgis"
  echo "Linked plugin -> ${PLUGINS_DIR}/cartoquery_qgis"

  INI_FILE="${INI_DIR}/QGIS3.ini"
  if [[ "${QGIS_BASE}" == *"QGIS4"* ]]; then
    INI_FILE="${INI_DIR}/QGIS4.ini"
  fi

  python3 - "${INI_FILE}" <<'PY'
import os
import sys

ini_path = sys.argv[1]
lines = []
if os.path.exists(ini_path):
    with open(ini_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()

out = []
in_section = False
found_section = False
updated_key = False

for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        if in_section and not updated_key:
            out.append("cartoquery_qgis=true")
            updated_key = True
        in_section = (stripped == "[PythonPlugins]")
        if in_section:
            found_section = True
        out.append(line)
    elif in_section and stripped.startswith("cartoquery_qgis="):
        out.append("cartoquery_qgis=true")
        updated_key = True
    else:
        out.append(line)

if in_section and not updated_key:
    out.append("cartoquery_qgis=true")
elif not found_section:
    if out and out[-1] != "":
        out.append("")
    out.append("[PythonPlugins]")
    out.append("cartoquery_qgis=true")

with open(ini_path, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print(f"Enabled cartoquery_qgis=true in {ini_path}")
PY
done
