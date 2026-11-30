"""HTTP retry policy and bounded representation classification."""
from email.message import Message
from email.utils import parsedate_to_datetime
import random
import re
import time

TEMPORARY = {
    408:"Request timed out", 421:"Misdirected request", 425:"Origin asked to retry later",
    429:"Server rate limit", 500:"Origin server error", 502:"Bad gateway",
    503:"Service unavailable", 504:"Gateway timeout", 520:"Cloudflare received an unexpected origin response",
    521:"Cloudflare could not reach the origin", 522:"Cloudflare connection timed out",
    523:"Cloudflare could not route to the origin", 524:"Cloudflare origin response timed out",
}
INTERVENTION = {
    525:"Cloudflare could not complete TLS with the origin",
    526:"Cloudflare rejected the origin certificate",
    530:"Cloudflare could not resolve the origin",
}

def retry_after(header,now=None):
    now=time.time() if now is None else now
    header=header.strip()
    if re.fullmatch(r"[0-9]{1,12}",header):
        return int(header)
    if header.isdecimal():
        return 86400*365
    if header:
        try:return max(0,parsedate_to_datetime(header).timestamp()-now)
        except (ValueError,TypeError,OverflowError,OSError):pass
    return 0

def retry_delay(tries,requested=0):
    local=min(300,2**min(tries,9))
    return max(requested,min(300,local*random.uniform(.85,1.15)))

def filename(headers):
    if header:=headers.get("Content-Disposition"):
        msg=Message()
        msg["Content-Disposition"]=header
        return msg.get_filename()
    return None

def representation(headers,prefix):
    media_type=headers.get("Content-Type","").split(";",1)[0].lower().strip()
    body=prefix.lstrip(b"\xef\xbb\xbf \r\n\t")
    if prefix.startswith((b"\xff\xfe",b"\xfe\xff")):
        body=prefix.decode("utf-16",errors="ignore").lstrip().encode("utf-8")
    sample=body.lower()
    # Several hosts mislabel an error/landing page as application/octet-stream.
    if media_type in ("text/html","application/xhtml+xml") or re.match(
        rb"(?:<\?xml[^>]*>\s*|<!--.*?-->\s*)*(?:<!doctype\s+html\b|<(?:html|head|body|title|form|script|meta|iframe|div|h1)\b)",sample,re.S
    ):
        return "HTML"
    if media_type in ("application/vnd.apple.mpegurl","application/x-mpegurl","application/dash+xml") or sample.startswith(b"#extm3u") or re.search(rb"<mpd(?:\s|>)",sample[:2048]):
        return "Media"
    if media_type=="application/x-bittorrent" or sample.startswith(b"d8:announce") or sample.startswith(b"d4:info"):
        return "Torrent"
    if media_type in ("application/metalink4+xml","application/metalink+xml") or re.search(rb"<metalink(?:\s|>)",sample[:2048]):
        return "Metalink"
    return "File"
