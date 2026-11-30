from http_policy import filename,representation
from html.parser import HTMLParser
import re
from urllib.parse import urljoin,urlsplit
from transfer import response,length,Issue,check
from storage import check_url,clean_name

def inspect_http(url,stop):
    with response(url,{"Range":"bytes=0-8191"},stop,{}) as res:
        name=filename(res.headers)
        span=re.fullmatch(r"bytes 0-(\d+)/(\d+)",res.headers.get("Content-Range",""),re.I)
        ranged=res.status_code==206 and bool(span) and int(span[1])==min(8191,int(span[2])-1) and length(res) in (-1,int(span[1])+1)
        prefix=res.raw.read1(8192,decode_content=False) if res.status_code!=416 else b""
        return {"name":clean_name(name) if name else None,"size":int(span[2]) if ranged else length(res) if res.status_code==200 else -1,"ranges":ranged,"type":res.headers.get("Content-Type","").split(";")[0],"kind":representation(res.headers,prefix),"host":urlsplit(res.url).hostname}

class Anchors(HTMLParser):
    def __init__(self,base):
        super().__init__(convert_charrefs=True)
        self.base=base
        self.links={}
    def handle_starttag(self,tag,attrs):
        if tag not in ("a","audio","video","source","img") or len(self.links)>=2000: return
        value=dict(attrs).get("href" if tag=="a" else "src")
        if not value: return
        url=urljoin(self.base,value).split("#",1)[0]
        try: check_url(url,("http","https"))
        except ValueError: return
        self.links[url]=None

def page_links(url,stop):
    check_url(url)
    with response(url,{},stop,{}) as res:
        if res.status_code!=200:
            raise Issue("Failed","The source did not return an HTML page.")
        p=Anchors(res.url)
        data=bytearray()
        for chunk in res.iter_content(32768):
            check(stop)
            data.extend(chunk)
            if len(data)>2*1024**2:
                raise Issue("Failed","The page exceeds the 2 MiB inspection limit.")
        if representation(res.headers,bytes(data[:8192]))!="HTML":
            raise Issue("Failed","The source did not return an HTML page.")
        p.feed(data.decode(res.encoding or "utf-8",errors="replace"))
        return list(p.links)

