"""Read only the privacy flag from a bounded metainfo document."""
from pathlib import Path

def is_public(source):
    try:
        with Path(source).open("rb") as file:
            data=file.read(16*1024**2+1)
        return public_metadata(data)
    except (OSError,ValueError):
        return False

def public_metadata(data):
    if len(data)>16*1024**2 or not data.startswith(b"d"):
        return False
    cursor=0
    def string():
        nonlocal cursor
        colon=data.index(b":",cursor,min(len(data),cursor+10))
        size_raw=data[cursor:colon]
        if not size_raw.isdigit():raise ValueError()
        end=colon+1+int(size_raw)
        if end>len(data):raise ValueError()
        cursor=end
        return data[colon+1:end]
    def parse(depth,keypath=()):
        nonlocal cursor
        if depth>32 or cursor>=len(data):raise ValueError()
        marker=data[cursor:cursor+1]
        if marker in (b"d",b"l"):
            cursor+=1
            info=None
            private=0
            previous=None
            while data[cursor:cursor+1]!=b"e":
                if marker==b"d":
                    key=string()
                    if previous is not None and previous>=key:raise ValueError()
                    previous=key
                    child_path=(keypath+(key,)) if depth<2 else ()
                    value=parse(depth+1,child_path)
                    if keypath==(b"info",) and key==b"private":
                        if type(value) is not int:raise ValueError()
                        private=value
                    if depth==0 and key==b"info":
                        info=value
                else:
                    parse(depth+1)
            cursor+=1
            if keypath==(b"info",) and marker==b"d":return private==0
            if depth==0:return info is True
            return None
        if marker==b"i":
            end=data.index(b"e",cursor+1,min(len(data),cursor+24))
            value=int(data[cursor+1:end])
            cursor=end+1
            return value
        string()
        return None
    try:
        result=parse(0)
        return result and cursor==len(data)
    except ValueError:
        return False
