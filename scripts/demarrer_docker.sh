#!/bin/sh
set -eu

reference=/app/prive/reference_edf
classeur=/app/prive/sources/reseau_et_contraintes_reference.xlsx

if [ ! -f "$reference/htb.sqlite" ]; then
    if [ ! -f "$classeur" ]; then
        echo "Déposez le classeur EDF dans prive/sources/reseau_et_contraintes_reference.xlsx." >&2
        exit 1
    fi
    env -u HTB_CONFIG_DIR -u HTB_CHEMIN_BASE python scripts/importer_reference_edf.py "$classeur"
fi

export HTB_CONFIG_DIR="$reference/config"
export HTB_CHEMIN_BASE="$reference/htb.sqlite"

python - <<'PY'
import sqlite3
import sys

from backend.app.config_loader import charger_configuration

configuration = charger_configuration()
if configuration.reseau.fond_carte is None:
    sys.exit("Contour IGN absent. Regénérez le profil EDF avec le classeur de référence.")
chemin = configuration.application.base_de_donnees.chemin
with sqlite3.connect(chemin.as_uri() + "?mode=ro", uri=True) as db:
    if not db.execute("SELECT 1 FROM journal_imports WHERE type_import = 'reference_edf'").fetchone():
        sys.exit("Base EDF incomplète. Regénérez le profil EDF avec le classeur de référence.")
PY

exec uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
