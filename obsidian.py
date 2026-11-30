"""Shared Obsidian design tokens and Qt components."""
from functools import lru_cache
from pathlib import Path
from PySide6.QtCore import QEasingCurve, QPointF, QPropertyAnimation, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontDatabase, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

ASSETS=Path(__file__).parent/"assets"
INK="#09070d"
RAIL="#100c16"
SURFACE="#17111f"
ELEVATED="#20162b"
OUTLINE="#32253e"
IVORY="#e8dece"
MUTED="#ada0b6"
GOLD="#b49a63"
AMETHYST="#b98af4"
SUCCESS="#89c9a7"
WARN="#e5b779"
ERROR="#ed91a1"
EASE=QEasingCurve.Type.OutCubic
TIMINGS={"hover":135,"indicator":190,"page":200,"dialog":180,"rail":230,"startup":620,"completion":420}
_fonts_initialized=False

def fonts():
    global _fonts_initialized
    if _fonts_initialized:return
    for name in ("Cinzel.ttf","Inter.ttf"):
        QFontDatabase.addApplicationFont(str(ASSETS/"fonts"/name))
    _fonts_initialized=True

def numeric(size=26):
    font=QFont("Inter")
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold)
    if hasattr(QFont,"setFeature"):
        font.setFeature(QFont.Tag.fromString("tnum"),1)
    return font

def motion(widget,kind):
    window=widget.window()
    owner=window if hasattr(window,"db") else window.parentWidget()
    if not owner or not hasattr(owner,"db"):
        return TIMINGS[kind] if widget.isVisible() else 0
    if owner.isMinimized() or not owner.isVisible() or getattr(getattr(owner,"queue",None),"gaming_active",False):
        return 0
    quality=owner.db.setting("motion_quality","Reduced" if owner.db.setting("reduced_motion",False) else "Balanced")
    if quality=="Off" or quality=="Reduced" and kind in ("page","startup","dialog","completion"):
        return 0
    return int(TIMINGS[kind]*{"Full":1,"Balanced":.85,"Reduced":.5}.get(quality,.85))

class CommandButton(QPushButton):
    def __init__(self,text):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self.hover=0.0
        self.hover_motion=QVariantAnimation(self)
        self.hover_motion.setEasingCurve(EASE)
        self.hover_motion.valueChanged.connect(self.set_hover)
        self.indicator=0.0
        self.indicator_motion=QVariantAnimation(self)
        self.indicator_motion.setEasingCurve(EASE)
        self.indicator_motion.valueChanged.connect(self.set_indicator)
        self.toggled.connect(self.active)

    def variation(self,animation,kind,start,end,setter):
        animation.stop()
        delay=motion(self,kind)
        if not delay:
            setter(end)
            return
        animation.setDuration(delay)
        animation.setStartValue(start)
        animation.setEndValue(end)
        animation.start()

    def set_hover(self,value):
        self.hover=value
        self.update()

    def set_indicator(self,value):
        self.indicator=value
        self.update()

    def enterEvent(self,event):
        self.variation(self.hover_motion,"hover",self.hover,1.,self.set_hover)
        super().enterEvent(event)

    def leaveEvent(self,event):
        self.variation(self.hover_motion,"hover",self.hover,0.,self.set_hover)
        super().leaveEvent(event)

    def active(self,checked):
        self.variation(self.indicator_motion,"indicator",self.indicator,float(checked),self.set_indicator)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.hover==0 and self.indicator==0:
            return
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.hover:
            painter.setBrush(Qt.NoBrush)
            color=QColor(AMETHYST)
            color.setAlphaF(.24*self.hover)
            painter.setPen(QPen(color,1))
            painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),7,7)
        if self.objectName()=="nav" and self.indicator:
            clr=QColor(AMETHYST)
            clr.setAlphaF(self.indicator)
            painter.setPen(Qt.NoPen)
            painter.setBrush(clr)
            height=(self.height()-12)*self.indicator
            painter.drawRoundedRect(QRectF(1,(self.height()-height)/2,2.5,height),1,1)

@lru_cache(maxsize=1)
def cover_image():
    return QPixmap(str(ASSETS/"obsidian-seal.png"))

class Hero(QFrame):
    def __init__(self,title,description,large=False):
        super().__init__()
        self.large=large
        self.setObjectName("hero" if large else "pageHeader")
        self.setMinimumHeight(143 if large else 75)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(26 if large else 1,14 if large else 1,20,17 if large else 10)
        layout.setSpacing(4)
        if large:
            edition=QLabel("OBSIDIAN EDITION")
            edition.setObjectName("edition")
            layout.addWidget(edition)
        heading=QLabel(title)
        heading.setObjectName("heroTitle" if large else "title")
        layout.addWidget(heading)
        self.description=QLabel(description)
        self.description.setObjectName("muted")
        self.description.setWordWrap(True)
        layout.addWidget(self.description)
        layout.addStretch()

    def paintEvent(self,event):
        super().paintEvent(event)
        painter=QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if not self.large:
            painter.setPen(QPen(QColor(OUTLINE),1))
            painter.drawLine(0,self.height()-1,self.width(),self.height()-1)
            painter.setPen(QPen(QColor(GOLD),1))
            painter.drawLine(0,self.height()-1,43,self.height()-1)
            return
        rect=QRectF(self.rect()).adjusted(1,1,-1,-1)
        edge=QPainterPath()
        edge.addRoundedRect(rect,9,9)
        painter.save()
        painter.setClipPath(edge)
        painter.fillRect(rect,QColor("#110b17"))
        art=cover_image()
        if not art.isNull():
            # Keep art anchored right at both narrow and wide desktop sizes.
            width=rect.width()
            source_height=min(art.height(),rect.height()*art.width()/max(560,width))
            center=(art.height()-source_height)*.52
            painter.drawPixmap(rect,art,QRectF(0,center,art.width(),source_height))
        mask=QLinearGradient(0,0,rect.width(),0)
        mask.setColorAt(0,QColor("#120b18"))
        mask.setColorAt(.37,QColor(17,11,23,228))
        mask.setColorAt(.74,QColor(17,11,23,43))
        mask.setColorAt(1,QColor(8,6,11,22))
        painter.fillRect(rect,mask)
        painter.restore()
        painter.setPen(QPen(QColor("#4b3949"),1))
        painter.drawPath(edge)
        painter.setPen(QPen(QColor(GOLD),1))
        for x,d in ((9,1),(self.width()-10,-1)):
            painter.drawLine(x,11,x+14*d,11)
            painter.drawLine(x,11,x,25)

def metric(title,caption="",code=None,icon=None):
    card=QFrame()
    card.setObjectName("metricCard")
    layout=QVBoxLayout(card)
    layout.setContentsMargins(14,11,14,10)
    layout.setSpacing(5)
    top=QHBoxLayout()
    top.setSpacing(7)
    if icon and code:
        image=QLabel()
        image.setPixmap(icon(code,AMETHYST,16).pixmap(16,16))
        top.addWidget(image)
    key=QLabel(title)
    key.setObjectName("metricKey")
    top.addWidget(key)
    top.addStretch()
    layout.addLayout(top)
    value=QLabel("—")
    value.setObjectName("metric")
    value.setFont(numeric())
    value.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Preferred)
    layout.addWidget(value)
    if caption:
        text=QLabel(caption)
        text.setObjectName("fine")
        layout.addWidget(text)
    return card,value

def theme(accent=AMETHYST):
    fonts()
    return """
* { font-family: "Inter", "Segoe UI"; font-size: 12px; color: IVORY; }
QMainWindow,QDialog,QWidget#base {background:INK;}
QWidget#rail {background:RAIL;border-right:1px solid #2d2238;}
QFrame#command {background:#110d18;border-bottom:1px solid #2b2235;}
QFrame#surface,QFrame#metricCard {background:SURFACE;border:1px solid OUTLINE;border-radius:9px;}
QFrame#metricCard {background:#17111e;border-color:#362941;}
QFrame#statusPanel {background:#130e19;border-top:1px solid #2c2335;}
QMenu,QToolTip,QComboBox QAbstractItemView {background:ELEVATED;color:IVORY;border:1px solid #453453;}
QMenu::item {padding:7px 26px 7px 18px;min-width:190px;}
QMenu::item:selected {background:#352445;color:#fff4e5;}
QMenu::item:disabled {color:#776982;}
QMenu::separator {height:1px;background:#3a2c45;margin:5px 9px;}
QToolTip {padding:6px;}
QLabel {background:transparent;border:0;}
QLabel#brand,QLabel#heroTitle,QLabel#title {font-family:"Cinzel","Georgia";font-weight:650;}
QLabel#brand {font-size:14px;color:#eee2cc;}
QLabel#edition,QLabel#eyebrow {font-size:9px;font-weight:650;color:#bea376;}
QLabel#edition {font-size:10px;letter-spacing:1px;}
QLabel#heroTitle {font-size:35px;color:#f4e8d7;}
QLabel#title {font-size:27px;color:#f4e8d7;}
QLabel#section {font-size:15px;font-weight:650;}
QLabel#metric {font-size:23px;font-weight:640;color:#f1e7da;}
QLabel#metricKey {font-size:10px;color:#beafc5;font-weight:620;}
QLabel#muted {color:MUTED;}
QLabel#fine {font-size:10px;color:#ac9db5;}
QLabel#gold {color:#d2b887;font-size:11px;font-weight:600;}
QLabel#success {color:#a4d4b6;}
QLabel#dangerText {color:#efabb6;}
QPushButton,QToolButton {background:#21172c;border:1px solid #3d2c4c;border-radius:7px;padding:7px 11px;}
QPushButton {min-height:15px;}
QPushButton:hover,QToolButton:hover {background:#2e203b;}
QPushButton:pressed,QToolButton:pressed {background:#18111f;border-color:#775b89;}
QPushButton:focus,QToolButton:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QTreeWidget:focus,QListWidget:focus {border-color:ACCENT;}
QPushButton:disabled {color:#736780;background:#18131e;border-color:#2b2235;}
QPushButton#primary {background:ACCENT;color:#180e23;border-color:ACCENT;font-weight:690;}
QPushButton#primary:hover {background:#d2b1f7;}
QPushButton#primary:pressed {background:#9a72d4;}
QPushButton#danger {background:#572c3c;border-color:#835367;color:#f9d3da;font-weight:650;}
QPushButton#danger:hover {background:#743b52;}
QPushButton#nav {text-align:left;padding:6px 10px;border:1px solid transparent;background:transparent;color:#c4b7ce;font-size:11px;}
QPushButton#nav:hover {background:#21172c;}
QPushButton#nav:checked {background:#2b1e3b;color:#efe1fb;border-color:#473456;font-weight:700;}
QPushButton#group {text-align:left;padding:5px 4px;border:1px solid transparent;background:transparent;color:#bca27b;font-size:9px;font-weight:680;}
QPushButton#ghost {background:transparent;border-color:#352741;}
QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox,QDateTimeEdit,QListWidget,QTreeWidget,QTableWidget,QKeySequenceEdit {background:#120e18;border:1px solid #3a2c45;border-radius:7px;padding:6px;selection-background-color:#4e356a;}
QLineEdit#linkInput {padding:6px 10px;background:#15101d;border-color:#413052;}
QComboBox QAbstractItemView {selection-background-color:#53396c;padding:4px;outline:0;}
QScrollArea,QScrollArea>QWidget>QWidget {border:0;background:transparent;}
QScrollBar:vertical {background:transparent;width:7px;}
QScrollBar:horizontal {background:transparent;height:7px;}
QScrollBar::handle {background:#52405d;border-radius:3px;min-height:25px;min-width:25px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0;}
QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {width:0;}
QTreeWidget,QListWidget,QTableWidget {alternate-background-color:#171020;outline:0;}
QListWidget::item,QTreeWidget::item {padding:5px;}
QListWidget::item:selected,QTreeWidget::item:selected {background:#342348;color:#f4e8ff;}
QHeaderView {background:#201629;}
QHeaderView::section {background:#201629;color:#bbaeC4;border:0;border-bottom:1px solid #352741;padding:8px;}
QProgressBar {background:#32243d;border:0;border-radius:3px;min-height:6px;max-height:6px;text-align:center;}
QProgressBar::chunk {background:ACCENT;border-radius:3px;}
QTabWidget::pane {border:1px solid #34253f;border-radius:6px;}
QTabBar::tab {padding:8px 13px;background:#23182e;}
QTabBar::tab:selected {background:#38284b;color:#f1dffa;}
QCheckBox {spacing:8px;}
QCheckBox::indicator,QTreeWidget::indicator,QListWidget::indicator {width:13px;height:13px;}
QDialogButtonBox {background:transparent;}
QStatusBar {background:#100b16;}
""".replace("ACCENT",accent).replace("SURFACE",SURFACE).replace("ELEVATED",ELEVATED).replace("OUTLINE",OUTLINE).replace("IVORY",IVORY).replace("MUTED",MUTED).replace("RAIL",RAIL).replace("INK",INK)
