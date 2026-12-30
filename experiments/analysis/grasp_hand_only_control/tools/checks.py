"""完了判定 i・j の検査。前の契約の gmd_checks.py を、置き場だけを本契約のものにして使う（前の契約の checks.py の写し）。本体の .venv。 checks.py reads|secrets"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gho_common as C  # noqa: E402
import gmd_checks as G  # noqa: E402

G.C = C
{"reads": G.reads, "secrets": G.secrets}[sys.argv[1]]()
