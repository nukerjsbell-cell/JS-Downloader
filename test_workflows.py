import hashlib
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from discovery import Anchors
from organization import apply_rules,validate
from file_tools import move_completed
from queue_service import Queue
from storage import Store
from transfer import Issue
from automation import Conditions

class Workflows(unittest.TestCase):
    def test_discovery_filters_schemes_and_deduplicates(self):
        parser=Anchors("https://example.org/pkg/")
        parser.feed('<a href="item.zip">Download</a><a href="item.zip#next">Again</a><img src="data:image/png,abc"><script src="js.js"></script>')
        self.assertEqual(list(parser.links),["https://example.org/pkg/item.zip"])
    def test_organization_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest=Path(tmp)
            rule=validate(dict(domain="*.example.org",pattern="*.mp4",minimum="1",folder="Library/{category}",template="{stem}-{domain}{ext}"))
            name,out=apply_rules("https://media.example.org/v.mp4","v.mp4",dest,{"size_hint":1024**2},[rule])
            self.assertEqual(out,dest/"Library"/"Videos")
            self.assertEqual(name,"v-media.example.org.mp4")
            with self.assertRaises(ValueError):validate({"folder":"../escape"})
    def test_move_rechecks_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            db=Store(d/"db")
            try:
                source=d/"original.bin"
                source.write_bytes(b"fixture")
                target=d/"new"
                target.mkdir()
                id=db.add("https://example.org/original.bin",dest=d)
                db.update(id,state="Completed",sha=hashlib.sha256(b"fixture").hexdigest(),final=str(source))
                dst=Path(move_completed(db,id,target,threading.Event()))
                self.assertEqual(dst.read_bytes(),b"fixture")
                self.assertFalse(source.exists())
                dst.write_bytes(b"changed")
                with self.assertRaises(Issue):move_completed(db,id,d,threading.Event())
                self.assertTrue(dst.exists())
            finally:db.db.close()
    def test_network_schedule(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Store(Path(tmp)/"db")
            try:
                q=Queue(db)
                id=db.add("https://example.org/a",opts={"network":"Approved"})
                with patch.object(q.conditions,"networks",return_value={"Elsewhere"}):
                    q.tick()
                self.assertEqual(db.get(id)["state"],"Queued")
            finally:db.db.close()

