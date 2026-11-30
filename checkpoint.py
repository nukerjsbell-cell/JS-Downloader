"""Snapshot only project source and documentation, with no live application data."""
import argparse
from pathlib import Path
import zipfile
parser=argparse.ArgumentParser()
parser.add_argument("name")
args=parser.parse_args()
if not args.name.replace("-","").replace(".","").isalnum():
    parser.error("Use a short checkpoint name.")
root=Path(__file__).parent
folder=root/"checkpoints"/args.name
folder.mkdir(exist_ok=True,parents=True)
with zipfile.ZipFile(folder/"source.zip","x",zipfile.ZIP_DEFLATED) as zip:
    for p in sorted(root.iterdir()):
        if p.is_file() and p.suffix in (".py",".md",".lock",".txt",".spec",".ico",".png"):
            zip.write(p,p.relative_to(root))
    for sub in ("browser","licenses","assets"):
        for p in sorted((root/sub).rglob("*")):
            if p.is_file():zip.write(p,p.relative_to(root))
print(folder/"source.zip")
