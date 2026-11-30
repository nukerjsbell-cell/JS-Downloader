from pathlib import Path
import shutil
import sys
from importlib.metadata import distribution

root=(Path(sys.argv[1]) if len(sys.argv)>1 else Path("dist/JSDownloader"))/"licenses"
root.mkdir(parents=True,exist_ok=True)
for name in ("requests","urllib3","certifi","idna","charset-normalizer","PySide6-Essentials","shiboken6","PyInstaller","packaging","setuptools"):
    dist=distribution(name)
    target=root/name
    for item in dist.files:
        if any(k in item.name.lower() for k in ("license","copying","notice","copyright")) and dist.locate_file(item).is_file():
            target.mkdir(exist_ok=True)
            shutil.copyfile(dist.locate_file(item),target/item.name)
shutil.copyfile(Path(sys.base_prefix)/"LICENSE.txt",root/"Python-LICENSE.txt")
for f in Path("licenses").iterdir():
    if f.is_dir(): shutil.copytree(f,root/f.name,dirs_exist_ok=True)
    else: shutil.copyfile(f,root/f.name)

