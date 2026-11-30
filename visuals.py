from collections import deque
from functools import lru_cache
from obsidian import CommandButton,theme
from PySide6.QtCore import Qt,QPointF,QRectF,QSize
from PySide6.QtGui import QColor,QFont,QIcon,QLinearGradient,QPainter,QPainterPath,QPen,QPixmap
from PySide6.QtWidgets import QWidget,QLabel,QPushButton,QFrame,QVBoxLayout,QStyledItemDelegate,QStyleOptionViewItem,QStyle,QApplication

def human(n):
    if n is None or n<0: return "Unknown"
    for u in ("B","KiB","MiB","GiB","TiB"):
        if n<1024 or u=="TiB":
            return f"{n:.0f} {u}" if u=="B" else f"{n:.1f} {u}"
        n/=1024

@lru_cache(maxsize=160)
def icon(code,color="#c2afcf",size=20):
    pix=QPixmap(size*2,size*2)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.TextAntialiasing)
    if not line_icon(p,code,color,size):
        f=QFont("Segoe Fluent Icons")
        f.setPixelSize(int(size*1.65))
        p.setFont(f)
        p.setPen(QColor(color))
        p.drawText(pix.rect(),Qt.AlignCenter,chr(code))
    p.end()
    pix.setDevicePixelRatio(2)
    return QIcon(pix)

def line_icon(painter,code,color,size):
    paths={
        0xe80f:[[(3,10),(10,3),(17,10)],[(5,9),(5,17),(15,17),(15,9)],[(8,17),(8,12),(12,12),(12,17)]],
        0xe896:[[(10,2),(10,13)],[(5.5,8.5),(10,13),(14.5,8.5)],[(4,16),(16,16)]],
        0xe898:[[(10,13),(10,2)],[(5.5,6.5),(10,2),(14.5,6.5)],[(4,16),(16,16)]],
        0xe945:[[(11,2),(4,11),(9,11),(8,18),(16,8),(11,8),(11,2)]],
        0xe823:[[(3,5),(17,5)],[(3,10),(15,10)],[(3,15),(12,15)]],
        0xe769:[[(7,4),(7,16)],[(13,4),(13,16)]],
        0xe768:[[(6,3),(15,10),(6,17),(6,3)]],
        0xe930:[[(4,10),(8,14),(16,6)]],
        0xe838:[[(3,6),(17,6),(17,16),(3,16),(3,6)],[(2,3),(18,3),(18,6),(2,6),(2,3)],[(8,10),(12,10)]],
        0xe8b7:[[(3,5),(8,5),(10,7),(17,7),(17,16),(3,16),(3,5)]],
        0xe9ec:[[(3,3),(3,17),(18,17)],[(6,13),(10,8),(13,11),(18,5)]],
        0xe700:[[(4,5),(16,5)],[(4,10),(16,10)],[(4,15),(16,15)]]
    }
    if code not in paths:return False
    painter.save()
    painter.scale(size/10,size/10)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(color),1.15,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    for points in paths[code]:
        curve=QPainterPath(QPointF(*points[0]))
        for x,y in points[1:]:curve.lineTo(x,y)
        painter.drawPath(curve)
    painter.restore()
    return True

@lru_cache(maxsize=12)
def logo(size=128):
    """Engraved JS seal rendered at native icon size."""
    pm=QPixmap(size,size)
    pm.fill(Qt.transparent)
    p=QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size/100,size/100)
    shape=QPainterPath(QPointF(24,5))
    for x,y in ((76,5),(95,24),(95,76),(76,95),(24,95),(5,76),(5,24),(24,5)):
        shape.lineTo(x,y)
    shape.closeSubpath()
    stone=QLinearGradient(16,1,72,98)
    stone.setColorAt(0,QColor("#221831"))
    stone.setColorAt(.62,QColor("#110b1b"))
    stone.setColorAt(1,QColor("#432665"))
    p.setBrush(stone)
    p.setPen(QPen(QColor("#c4a775"),4))
    p.drawPath(shape)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor("#745584"),1.8))
    p.drawEllipse(QRectF(15,15,70,70))
    p.setPen(QPen(QColor("#d4b987"),2))
    p.drawLine(QPointF(47,12),QPointF(53,12))
    p.drawLine(QPointF(47,88),QPointF(53,88))
    f=QFont("Cinzel")
    f.setPixelSize(43)
    f.setWeight(QFont.Weight.Bold)
    p.setFont(f)
    p.setPen(QColor("#f3dfb6"))
    p.drawText(QRectF(4,9,92,76),Qt.AlignCenter,"JS")
    p.end()
    return pm

def label(text,style=""):
    q=QLabel(text)
    q.setTextFormat(Qt.PlainText)
    q.setObjectName(style)
    return q

def button(text,fn,primary=False,code=None):
    q=CommandButton(text)
    q.clicked.connect(fn)
    q.setCursor(Qt.PointingHandCursor)
    if primary: q.setObjectName("primary")
    if code: q.setIcon(icon(code))
    return q

def surface():
    f=QFrame()
    f.setObjectName("surface")
    return f

class Graph(QWidget):
    def __init__(self):
        super().__init__()
        self.points=deque(maxlen=60)
        self.setMinimumHeight(88)
        self.setMaximumHeight(144)
        self.accent="#b484ff"
    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w,h=self.width()-2,self.height()-22
        f=QFont("Segoe UI")
        f.setPixelSize(10)
        p.setFont(f)
        for i in range(4):
            y=4+(h-8)*i/3
            p.setPen(QPen(QColor("#33283f"),1,Qt.DotLine))
            p.drawLine(QPointF(0,y),QPointF(w,y))
        for i in range(5):
            x=(w-1)*i/4
            p.setPen(QPen(QColor("#2e243a"),1,Qt.DotLine))
            p.drawLine(QPointF(x,4),QPointF(x,h-4))
        pts=list(self.points)
        scale=max(max(pts,default=0)*1.15,1024)
        pts=[(w*(60-len(pts)+i)/59,max(3,h-5-v/scale*(h-12))) for i,v in enumerate(pts)]
        if pts:
            path=QPainterPath(QPointF(*pts[0]))
            for point in pts[1:]:
                path.lineTo(QPointF(*point))
            fill=QPainterPath(path)
            fill.lineTo(w,h)
            fill.lineTo(pts[0][0],h)
            fill.closeSubpath()
            grad=QLinearGradient(0,0,0,h)
            grad.setColorAt(0,QColor(175,110,255,105))
            grad.setColorAt(1,QColor(175,110,255,7))
            p.fillPath(fill,grad)
            p.setPen(QPen(QColor(self.accent),2.5))
            p.drawPath(path)
            p.setBrush(QColor(self.accent))
            p.drawEllipse(QPointF(*pts[-1]),2.5,2.5)
        p.setPen(QColor("#ac9cba"))
        p.drawText(0,h+16,"60s ago")
        p.drawText(w-23,h+16,"Now")



