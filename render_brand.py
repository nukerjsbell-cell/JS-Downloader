"""Export the code-native JS seal for the Windows shell and browser extension."""
import argparse
from pathlib import Path
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QImage
from PIL import Image
from obsidian import fonts
from visuals import logo

def main():
    arg=argparse.ArgumentParser()
    arg.add_argument("directory",type=Path)
    paths=arg.parse_args().directory
    paths.mkdir(exist_ok=True,parents=True)
    app=QApplication([])
    fonts()
    for size in (16,32,48,128,256):
        assert logo(size).save(str(paths/f"obsidian-{size}.png"))
    frames=[]
    for size in (16,24,32,48,64,128,256):
        qt=logo(size).toImage().convertToFormat(QImage.Format_RGBA8888)
        frames.append(Image.frombytes("RGBA",(size,size),bytes(qt.bits())))
    frames[-1].save(paths/"obsidian.ico",sizes=[im.size for im in frames],append_images=frames[:-1])
if __name__=="__main__":main()
