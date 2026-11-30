"""Small, state-driven animations. Widgets retain Qt focus and accessibility."""
from PySide6.QtCore import QPropertyAnimation,QRectF,Qt,QTimer,QVariantAnimation
from PySide6.QtGui import QColor,QPainter,QPen
from PySide6.QtWidgets import QCheckBox,QComboBox,QDialog,QMenu
from obsidian import AMETHYST,EASE,IVORY,MUTED,motion

def fade(widget,kind,start=0.82):
    length=motion(widget,kind)
    if not length:return
    running=getattr(widget,"entrance",None)
    if running:
        running.stop()
        start=widget.windowOpacity()
    widget.setWindowOpacity(start)
    anim=QPropertyAnimation(widget,b"windowOpacity",widget)
    anim.setDuration(length)
    anim.setStartValue(start)
    anim.setEndValue(1.)
    anim.setEasingCurve(EASE)
    widget.entrance=anim
    anim.start()

class ObsidianDialog(QDialog):
    def showEvent(self,event):
        super().showEvent(event)
        fade(self,"dialog")

    def hideEvent(self,event):
        animation=getattr(self,"entrance",None)
        if animation:animation.stop()
        self.setWindowOpacity(1.)
        super().hideEvent(event)

class Menu(QMenu):
    def showEvent(self,event):
        super().showEvent(event)
        fade(self,"hover",.83)

class Choice(QComboBox):
    def showPopup(self):
        super().showPopup()
        popup=self.view().window()
        if popup is not self.window() and motion(self,"hover"):
            fade(popup,"hover",.76)

class Toggle(QCheckBox):
    def __init__(self,text):
        super().__init__(text)
        self.position=0.0
        self.slide=QVariantAnimation(self)
        self.slide.setEasingCurve(EASE)
        self.slide.valueChanged.connect(self.advanced)
        self.toggled.connect(self.slide_to)
        self.setMinimumHeight(24)

    def advanced(self,value):
        self.position=value
        self.update()

    def slide_to(self,on):
        self.slide.stop()
        timing=motion(self,"hover")
        if not timing:
            self.advanced(float(on))
            return
        self.slide.setDuration(timing)
        self.slide.setStartValue(self.position)
        self.slide.setEndValue(float(on))
        self.slide.start()

    def paintEvent(self,event):
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        y=(self.height()-16)/2
        q=QRectF(1,y,30,16)
        p.setBrush(QColor("#5a3b77" if self.isChecked() else "#2e2337"))
        accent=QColor(AMETHYST if self.hasFocus() else "#5b4567")
        p.setPen(QPen(accent,1))
        p.drawRoundedRect(q,8,8)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f2dcff" if self.isChecked() else "#9b88a7"))
        p.drawEllipse(QRectF(4+14*self.position,y+3,10,10))
        p.setPen(QColor(IVORY if self.isEnabled() else MUTED))
        p.drawText(QRectF(39,0,self.width()-39,self.height()),Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.text(),Qt.ElideRight,max(0,self.width()-39)))
