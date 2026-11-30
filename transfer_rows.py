from PySide6.QtCore import QRectF,Qt
from PySide6.QtGui import QColor,QFont,QPainter,QPen
from PySide6.QtWidgets import QApplication,QStyle,QStyledItemDelegate,QStyleOptionViewItem
from obsidian import AMETHYST,IVORY,MUTED,SUCCESS,WARN,numeric

class TransferRows(QStyledItemDelegate):
    def paint(self,painter,option,index):
        data=index.data(Qt.UserRole+1)
        if not data or option.rect.height()<41:
            return super().paint(painter,option,index)
        box=QStyleOptionViewItem(option)
        self.initStyleOption(box,index)
        box.text=""
        box.icon=type(box.icon)()
        (option.widget.style() if option.widget else QApplication.style()).drawControl(QStyle.CE_ItemViewItem,box,painter,option.widget)
        painter.save()
        painter.setClipRect(option.rect)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setOpacity(data.get("opacity",1.0))
        bounds=QRectF(option.rect).adjusted(0,3,0,-3)
        selection=bool(option.state & QStyle.State_Selected)
        painter.fillRect(bounds,QColor("#302140" if selection else "#1b1323" if index.row()%2==0 else "#17101e"))
        painter.setPen(QPen(QColor("#392a44" if selection else "#2b2134"),1))
        painter.drawLine(bounds.bottomLeft(),bounds.bottomRight())
        column=index.column()
        x,y,w,h=bounds.x()+8,bounds.y(),bounds.width()-16,bounds.height()
        if column==0:
            self.filename(painter,option,index,data,x,y,w,h)
        elif column==1:
            self.status(painter,index,data,x,y,w,h)
        elif column==2:
            self.progress(painter,data,x,y,w,h)
        elif column==3:
            self.size(painter,data,x,y,w,h)
        painter.restore()

    def filename(self,p,option,index,d,x,y,w,h):
        p.setPen(QPen(QColor("#4b3657"),1))
        p.setBrush(QColor("#2a1b36"))
        p.drawRoundedRect(QRectF(x,y+(h-34)/2,34,34),7,7)
        image=index.data(Qt.DecorationRole)
        if image:image.paint(p,int(x+7),int(y+(h-20)/2),20,20)
        x+=44
        w-=44
        f=QFont(option.font)
        f.setWeight(QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(IVORY))
        title=p.fontMetrics().elidedText(index.data() or "",Qt.ElideMiddle,max(5,int(w)))
        p.drawText(QRectF(x,y+2,w,h*.46),Qt.AlignVCenter,title)
        f.setWeight(QFont.Weight.Normal)
        f.setPixelSize(10)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        info=d["kind"]+"  /  "+d["category"]+("  ·  Resumable" if d["recoverable"] else "")
        info=p.fontMetrics().elidedText(info,Qt.ElideRight,max(5,int(w)))
        p.drawText(QRectF(x,y+h*.47,w,h*.45),Qt.AlignVCenter,info)

    def status(self,p,index,d,x,y,w,h):
        state=d["state"]
        text=index.data() or ""
        color,background=(SUCCESS,"#1c302a") if state=="Completed" else (WARN,"#33261e") if state in ("Failed","Paused","Needs attention","Link unavailable","Output removed","Partial removed","Waiting for connection") else ("#d3b8f1","#2e1f3e")
        p.setFont(numeric(10))
        available=max(10,int(w)-17)
        text=p.fontMetrics().elidedText(text,Qt.ElideRight,available)
        width=min(w,p.fontMetrics().horizontalAdvance(text)+21)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(background))
        p.drawRoundedRect(QRectF(x,y+(h-21)/2,width,21),4,4)
        p.setBrush(QColor(color))
        p.drawEllipse(QRectF(x+6,y+(h-4)/2,4,4))
        p.setPen(QColor(color))
        p.drawText(QRectF(x+14,y+(h-20)/2,width-15,20),Qt.AlignVCenter,text)

    def progress(self,p,d,x,y,w,h):
        value=d["percent"]
        text=f"{value:.0f}%" if value is not None else "—"
        p.setFont(numeric(11))
        p.setPen(QColor(IVORY))
        p.drawText(QRectF(x,y+3,w,h*.43),Qt.AlignVCenter,text)
        if d["eta"]:
            p.setPen(QColor(MUTED))
            p.drawText(QRectF(x,y+3,w,h*.43),Qt.AlignVCenter|Qt.AlignRight,d["eta"])
        p.setPen(Qt.NoPen)
        track=QColor("#392d44")
        fill=QColor(SUCCESS if d["state"]=="Completed" else AMETHYST)
        baseline=y+h*.68
        coverage=d.get("coverage")
        if coverage and d["state"]!="Completed":
            slot=w/len(coverage)
            for i,fraction in enumerate(coverage):
                length=max(0,slot-1)
                p.setBrush(track)
                p.drawRect(QRectF(x+i*slot,baseline,length,4))
                if fraction:
                    p.setBrush(fill)
                    p.drawRect(QRectF(x+i*slot,baseline,length*min(1,fraction),4))
        else:
            p.setBrush(track)
            p.drawRoundedRect(QRectF(x,baseline,w,4),2,2)
            if value and value>0:
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(x,baseline,w*min(100,value)/100,4),2,2)

    def size(self,p,d,x,y,w,h):
        p.setFont(numeric(11))
        p.setPen(QColor(IVORY))
        main=d["size"]
        sub=d["rate"] or (d["done"]+" saved" if d["active"] else "")
        p.drawText(QRectF(x,y+2,w,h*.46),Qt.AlignVCenter,main)
        if sub:
            p.setPen(QColor(AMETHYST if d["rate"] else MUTED))
            p.setFont(numeric(10))
            p.drawText(QRectF(x,y+h*.47,w,h*.45),Qt.AlignVCenter,sub)

