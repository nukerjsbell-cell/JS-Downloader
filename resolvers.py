"""Provider-specific resolution through documented public interfaces."""
from dataclasses import dataclass
import json
import re
from urllib.parse import parse_qsl,quote,unquote,urlencode,urlsplit,urlunsplit
from storage import check_url
from transfer import response, check, Issue

@dataclass(frozen=True)
class Link:
    url: str
    name: str
    size: int = -1
    checksum: str = ""

def json_document(url,stop):
    with response(url,{},stop,{}) as res:
        if res.status_code!=200:
            raise Issue("Failed","The provider did not return metadata.")
        data=bytearray()
        for chunk in res.iter_content(65536):
            check(stop)
            data.extend(chunk)
            if len(data)>8*1024**2:
                raise Issue("Needs attention","Provider metadata exceeds the inspection limit.")
        return json.loads(data)

def github(p,stop):
    match=re.fullmatch(r"/([\w.-]+)/([\w.-]+)/releases/(?:tag/([^/]+)|(latest))/?",p.path)
    if not match:return None
    owner,repo,tag,_=match.groups()
    api=f"https://api.github.com/repos/{owner}/{repo}/releases/"
    release=json_document(api+("tags/"+quote(unquote(tag),safe="") if tag else "latest"),stop)
    result=[]
    for asset in release.get("assets",[]):
        url=asset.get("browser_download_url","")
        parts=urlsplit(url)
        if parts.scheme!="https" or parts.hostname!="github.com" or not parts.path.startswith(f"/{owner}/{repo}/releases/download/"):continue
        check_url(url)
        digest=(asset.get("digest") or "").removeprefix("sha256:")
        result.append(Link(url,str(asset["name"]),int(asset["size"]),digest.lower() if re.fullmatch(r"[a-fA-F0-9]{64}",digest) else ""))
    return result

def dropbox(p,stop):
    if not re.match(r"/(?:s/|scl/fi/)",p.path):return None
    query=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True) if k not in ("dl","raw")]
    url=urlunsplit(p._replace(query=urlencode(query+[("dl","1")]),fragment=""))
    return [Link(url,unquote(p.path.rsplit("/",1)[-1]))]

def internet_archive(p,stop):
    match=re.fullmatch(r"/details/([A-Za-z0-9._-]+)/?",p.path)
    if not match or match[1] in (".",".."):return None
    key=match[1]
    doc=json_document("https://archive.org/metadata/"+key,stop)
    result=[]
    for f in doc.get("files",[])[:2000]:
        name=f.get("name")
        if not name or f.get("private") in (True,"true","1") or any(part in ("",".","..") for part in name.split("/")):continue
        digest=f.get("md5","")
        size=str(f.get("size",""))
        result.append(Link(f"https://archive.org/download/{key}/{quote(name,safe='/')}",name,int(size) if size.isdecimal() else -1,digest if re.fullmatch(r"[0-9a-fA-F]{32}",digest) else ""))
    return result

PROVIDERS={"github.com":github,"www.dropbox.com":dropbox,"dropbox.com":dropbox,"archive.org":internet_archive}

def resolve(url,stop):
    check_url(url)
    p=urlsplit(url)
    if p.scheme=="https" and p.port in (None,443) and (provider:=PROVIDERS.get(p.hostname)):
        return provider(p,stop)
    return None
