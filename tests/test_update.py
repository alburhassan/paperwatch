import datetime as dt
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from scripts import update as u

SAMPLE = {
    "id":"555555", "source":"MED", "doi":"10.0000/TEST.1",
    "title":"Example <i>RNA</i> &amp; transcription",
    "firstPublicationDate":"2026-12-10",
    "journalInfo":{"journal":{"title":"Example Journal"}},
    "authorList":{"author":[
        {"fullName":"Example Alice","lastName":"Example","firstName":"Alice","initials":"A"},
        {"fullName":"Landick Robert","lastName":"Landick","initials":"R","authorId":{"type":"ORCID","value":"0000-0000-0000-0000"}}
    ]},
    "abstractText":"<p>Fictional test abstract &amp; markup.</p>"
}

class TestUpdate(unittest.TestCase):
    def test_epmc_parse_and_match(self):
        p=u.parse_epmc(SAMPLE)
        self.assertEqual(p["title"],"Example RNA & transcription")
        self.assertEqual(p["abstract"],"Fictional test abstract & markup.")
        self.assertEqual(p["id"],"doi:10.0000/test.1")
        self.assertEqual(u.author_position({"surname":"Landick","initials":"R"},p["_authors"]),"last")
        self.assertEqual(u.author_position({"orcid":"0000-0000-0000-0000"},p["_authors"]),"last")
        self.assertEqual(u.author_position({"orcid":"0000-0000-0000-0001"},p["_authors"]),"unknown")
        self.assertIsNone(u.parse_epmc({**SAMPLE,"source":"PAT"}))
        self.assertEqual(u.parse_epmc({**SAMPLE,"source":"PPR","doi":None})["type"],"preprint")

    def test_openalex_parse(self):
        p=u.parse_openalex({"id":"https://openalex.org/W123","display_name":"Example","publication_date":"2026-12-05",
          "type":"preprint","doi":"https://doi.org/10.0000/Test.1","authorships":[{"author":{"id":"https://openalex.org/A123","display_name":"Robert Landick"}}],
          "primary_location":{"source":{"display_name":"Example archive"}},"abstract_inverted_index":{"world":[1],"hello":[0]}})
        self.assertEqual(p["abstract"],"hello world")
        self.assertEqual(u.author_position({"openalex_id":"A123"},p["_authors"]),"sole")
        self.assertEqual(p["doi"],"10.0000/test.1")
        self.assertEqual(p["type"],"preprint")

    def test_paging(self):
        first={"resultList":{"result":[SAMPLE]},"hitCount":2,"nextCursorMark":"next"}
        second={"resultList":{"result":[{**SAMPLE,"id":"555556"}]},"hitCount":2,"nextCursorMark":"end"}
        with patch.object(u,"get_json",side_effect=[first,second]) as fetch:
            result,truncated=u.get_epmc('AUTH:"Landick R"',"2025-12-17","2026-12-17",3)
            self.assertEqual(len(result),2)
            self.assertFalse(truncated)
            self.assertEqual(fetch.call_args_list[1].args[1]["cursorMark"],"next")
            self.assertIn("FIRST_PDATE",fetch.call_args_list[0].args[1]["query"])
        with patch.object(u,"get_json",return_value=first):
            self.assertTrue(u.get_epmc("test","2025-12-17","2026-12-17",1)[1])

    def test_merge_stable_id_and_matches(self):
        p=u.parse_epmc(SAMPLE)
        p["matches"]=[{"kind":"author","id":"a","method":"name","position":"last"}]
        prior={**p,"id":"epmc:MED:555555","aliases":["epmc:MED:555555"],"doi":"","first_seen":"2026-12-11"}
        newer={**p,"matches":[{"kind":"topic","id":"t","method":"keyword","position":None}],"sources":["OpenAlex"]}
        result=u.merge_records([prior],[newer],"2026-12-17","2024-12-17",{"a","t"})
        self.assertEqual(len(result),1)
        self.assertEqual(result[0]["first_seen"],"2026-12-11")
        self.assertEqual(result[0]["id"],prior["id"])
        self.assertEqual(len(result[0]["matches"]),2)
        self.assertEqual(len(result[0]["sources"]),2)
        self.assertIn("doi:10.0000/test.1",result[0]["aliases"])
        self.assertEqual(u.merge_records(result,[],"2026-12-17","2024-12-17",set()),[])

    def test_preprint_and_published_not_merged(self):
        p=u.parse_epmc(SAMPLE)
        p["title"]="Illustrative long transcription elongation title"
        p["matches"]=[{"kind":"topic","id":"t","method":"keyword"}]
        q={**p,"id":"doi:10.0000/pre","doi":"10.0000/pre","aliases":["doi:10.0000/pre"],"type":"preprint"}
        rows=u.merge_records([],[p,q],"2026-12-17","2024-12-17",{"t"})
        self.assertEqual(len(rows),2)
        self.assertEqual(len(rows[0]["related"]),1)

    def test_rss_escapes_xml(self):
        p=u.parse_epmc(SAMPLE)
        p["first_seen"]="2026-12-17"
        with tempfile.TemporaryDirectory() as directory:
            rss=Path(directory)/"feed.xml"
            u.generate_rss(rss,{"site_title":"Test & demo"},[p],dt.datetime(2026,12,17,tzinfo=u.UTC),"https://test.github.io/feed")
            tree=ET.parse(rss)
            self.assertEqual(tree.findtext("./channel/item/title"),"Example RNA & transcription")
            self.assertEqual(tree.findtext("./channel/item/guid"),p["id"])
            self.assertEqual(tree.find("./channel/{http://www.w3.org/2005/Atom}link").attrib["href"],"https://test.github.io/feed/feed.xml")

    def test_failure_retains_prior_and_writes_warning(self):
        config={"site_title":"Test","lookback_days":90,"retention_days":730,"max_pages_per_query":1,
                "authors":[],"topics":[{"id":"t","name":"Topic","query":"RNA"}]}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); (root/"data").mkdir()
            cfg=root/"config.json";cfg.write_text(json.dumps(config))
            args=["update.py","--config",str(cfg),"--site-dir",str(root),"--site-url","https://example.com"]
            with patch("sys.argv",args), patch.object(u,"get_epmc",return_value=([u.parse_epmc(SAMPLE)],False)),patch.object(u.time,"sleep"):
                u.main()
            before=json.loads((root/"data"/"papers.json").read_text())
            # This synthetic paper's date may be outside retention on future runs;
            # verify that the total outage nonetheless preserves exactly prior data.
            with patch("sys.argv",args),patch.object(u,"get_epmc",side_effect=RuntimeError("HTTP 503")),patch.object(u.time,"sleep"):
                u.main()
            after=json.loads((root/"data"/"papers.json").read_text())
            self.assertEqual(after["papers"],before["papers"])
            self.assertEqual(after["last_success_at"],before["last_success_at"])
            self.assertEqual(after["queries_successful"],0)
            self.assertTrue(after["warnings"])

    def test_config(self):
        config=json.loads((u.ROOT/"watchlist.json").read_text())
        u.validate(config)
        sself.assertEqual(
            u.make_epmc_query({"europe_pmc_query": 'AUTH:"Landick R"'}),
            'AUTH:"Landick R"'
        )
        self.assertEqual(u.make_epmc_query({"orcid":"https://orcid.org/0000-0000-0000-0000"}),'AUTHORID:"0000-0000-0000-0000"')
        config["topics"][0]["id"]=config["authors"][0]["id"]
        with self.assertRaises(ValueError): u.validate(config)

if __name__=="__main__": unittest.main()
