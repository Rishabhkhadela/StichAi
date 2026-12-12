from pathlib import Path
import sys
root=Path(__file__).resolve().parents[1]
for p in ("packages/embroidery-engine/src","packages/shared-schemas/src","services/api"): sys.path.insert(0,str(root/p))
sys.path.insert(0,str(root/"scripts"))
