"""Display coverage derived from persisted checkpoints."""
from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QColor,QPainter
from PySide6.QtWidgets import QWidget

def coverage(db,id,total,stop,bins=60):
    from transfer import check
    count=min(total,bins)
    if count<=0:return []
    bounds=[total*i//count for i in range(count+1)]
    sizes=[0]*count
    for row in db.blocks(id):
        check(stop)
        start=max(0,row["start"])
        end=min(total,start+row["size"])
        first=min(count-1,((start+1)*count-1)//total)
        for i in range(first,count):
            left,right=bounds[i],bounds[i+1]
            if left>=end:break
            sizes[i]+=max(0,min(right,end)-max(left,start))
    return [(bounds[i],bounds[i+1],sizes[i]) for i in range(count)]

class RangeMap(QWidget):
    def __init__(self,parts,parent=None):
        super().__init__(parent)
        self.parts=parts
        self.setFixedHeight(18)
        self.setAccessibleName("Verified versus pending byte ranges")
        self.setToolTip("Green represents durable verified checkpoint data. Purple represents pending bytes.")
    def paintEvent(self,event):
        if not self.parts:return
        painter=QPainter(self)
        height=self.height()-2
        total=self.parts[-1][1]
        painter.fillRect(self.rect(),QColor("#443053"))
        for left,right,done in self.parts:
            x=self.width()*left/total
            width=max(0,(right-left)*self.width()/total-.75)
            if done:
                ratio=min(1,done/(right-left))
                painter.fillRect(QRectF(x,height*(1-ratio)+1,width,height*ratio),QColor("#79d8b3"))
