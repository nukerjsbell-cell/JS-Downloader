from datetime import date
from fnmatch import fnmatchcase
from pathlib import Path
from urllib.parse import urlsplit
from storage import category,clean_name

FIELDS=[("pattern","Name pattern"),("domain","Domain pattern"),("kind","Category"),("minimum","Min MiB"),("maximum","Max MiB"),("folder","Subfolder"),("template","Name template")]
def validate(rule):
    for k in ("minimum","maximum"):
        if rule.get(k) and (not str(rule[k]).isdigit() or int(rule[k])>2**40):
            raise ValueError("Sizes must be nonnegative whole MiB.")
    if rule.get("minimum") and rule.get("maximum") and int(rule["maximum"])<int(rule["minimum"]):
        raise ValueError("Maximum size is smaller than the minimum.")
    sub=rule.get("folder","")
    if sub and (Path(sub).is_absolute() or any(clean_name(p)!=p for p in sub.replace("\\","/").split("/"))):
        raise ValueError("Use ordinary relative subfolders.")
    return rule

def apply_rules(source,name,dest,opts,rules):
    host=(urlsplit(source).hostname or "") if "://" in source else ""
    size=opts.get("size_hint",-1)
    for rule in rules:
        if any(rule.get(k) and not fnmatchcase(v.casefold(),rule[k].casefold()) for k,v in (("pattern",name),("domain",host),("kind",category(name)))):continue
        if rule.get("minimum") and size<int(rule["minimum"])*1024**2: continue
        if rule.get("maximum") and (size<0 or size>int(rule["maximum"])*1024**2):continue
        tokens={"stem":Path(name).stem,"ext":Path(name).suffix,"date":date.today().isoformat(),"domain":clean_name(host),"category":category(name)}
        def render(value):
            for key,val in tokens.items(): value=value.replace("{"+key+"}",val)
            return clean_name(value)
        if rule.get("template"): name=render(rule["template"])
        for p in rule.get("folder","").replace("\\","/").split("/"):
            if p: dest/=render(p)
        break
    return name,dest

def edit_rules(window):
    from PySide6.QtWidgets import QDialog,QVBoxLayout,QHBoxLayout,QTableWidget,QTableWidgetItem,QDialogButtonBox
    from visuals import button,label
    d=QDialog(window)
    d.setWindowTitle("Destination rules")
    d.resize(860,390)
    box=QVBoxLayout(d)
    box.addWidget(label("First matching rule wins. Blank conditions match all. Size rules use inspected metadata.","muted"))
    box.addWidget(label("Templates support {stem}, {ext}, {date}, {domain} and {category}.","fine"))
    table=QTableWidget(0,len(FIELDS))
    table.setHorizontalHeaderLabels([v for _,v in FIELDS])
    def add(rule):
        row=table.rowCount()
        table.insertRow(row)
        for col,(key,_) in enumerate(FIELDS):table.setItem(row,col,QTableWidgetItem(str(rule.get(key,""))))
    for rule in window.db.setting("rules",[]): add(rule)
    box.addWidget(table)
    row=QHBoxLayout()
    row.addWidget(button("Add rule",lambda:add({})))
    row.addWidget(button("Remove selected rule",lambda:table.removeRow(table.currentRow()) if table.currentRow()>=0 else None))
    box.addLayout(row)
    buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel)
    def save():
        try:
            rules=[validate({key:table.item(i,c).text().strip() for c,(key,_) in enumerate(FIELDS)}) for i in range(table.rowCount())]
        except ValueError as exc: return window.error(str(exc))
        window.db.save("rules",rules)
        d.accept()
    buttons.accepted.connect(save)
    buttons.rejected.connect(d.reject)
    box.addWidget(buttons)
    d.exec()

