#!/usr/bin/env python3
"""Regression samples are original; no network or email."""
import copy
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree as E
from epub import build, validate, X, EP, q, xml

def write_json(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf-8")
    return path

def fixture(language, blocks):
    return {"title":"阅读样例" if language=="zh" else "A River in Winter",
            "author":"Original offline fixture", "language":language,
            "source_url":"https://example.org/offline-sample",
            "scope":"Full text", "rights":"Original test material; authorized for testing.",
            "blocks":blocks}

class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dir=Path(self.temp.name)
        self.source=self.dir/"source.json"
        self.ann=self.dir/"annotations.json"
        self.file=self.dir/"sample.epub"

    def make_chinese(self):
        blocks=[{"type":"heading","text":"桥边的观察"},
                {"type":"paragraph","text":"清晨，河面很静。有人说：“水位变了。”"},
                {"type":"quote","text":"“变化的证据，应该能够被别人复查。”"},
                {"type":"paragraph","text":"  我们对照了去年的刻度，\n才发现差异来自季节，而不是流速。"},
                {"type":"figure","file":"diagram.svg","alt":"河岸示意图"},
                {"type":"caption","text":"图一：河岸示意图。"},
                {"type":"table","rows":[["月份","水位"],["一月","2.1 米"],["四月","2.5 米"]],"header":True},
                {"type":"source-note","text":"附注：本段是原创离线样例。"}]
        (self.dir/"diagram.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="30"><path d="M0 15 L100 15" stroke="blue"/></svg>',encoding="utf-8")
        write_json(self.source,fixture("zh",blocks))
        return blocks

    def make_english(self):
        t="The narrow strait was calm & clear. Later, the strait became turbulent."
        t2="We recorded the change. The record outlasted our visit."
        blocks=[{"type":"heading","text":"Observation"},
                {"type":"paragraph","text":t},
                {"type":"paragraph","text":t2}]
        annotations={
            "b1":{"sentences":[{"text":"Observation","translation":"观察"}],"words":[]},
            "b2":{"sentences":[
                {"text":"The narrow strait was calm & clear. ","translation":"狭窄的海峡风平浪静且清澈。"},
                {"text":"Later, the strait became turbulent.","translation":"后来，海峡变得波涛汹涌。"}],
                "words":[
                   {"term":"strait","offset":t.index("strait"),"meaning":"海峡；狭窄的水道。"},
                   {"term":"became turbulent","offset":t.index("became turbulent"),"meaning":"变得波涛汹涌，水流不稳定。"}]},
            "b3":{"sentences":[
                {"text":"We recorded the change. ","translation":"我们记录了这种变化。"},
                {"text":"The record outlasted our visit.","translation":"这份记录比我们的访问持续得更久。"}],
                "words":[{"term":"outlasted","offset":t2.index("outlasted"),"meaning":"比……持续得更久。"}]}
        }
        write_json(self.source,fixture("en",blocks))
        write_json(self.ann,annotations)
        return blocks,annotations

    def corrupt(self, mutate):
        target=self.dir/"corrupt.epub"
        with zipfile.ZipFile(self.file) as src, zipfile.ZipFile(target,"w") as out:
            for info in src.infolist():
                raw=src.read(info.filename)
                if info.filename=="EPUB/article.xhtml":
                    root=E.fromstring(raw)
                    mutate(root)
                    raw=xml(root,X)
                out.writestr(info,raw)
        return target

    def test_chinese_full_text_figure_table(self):
        blocks=self.make_chinese()
        report=build(self.source,None,self.file)
        self.assertEqual(report["sentence_notes"],0)
        self.assertEqual(report["word_notes"],0)
        self.assertEqual(report["figures"],1)
        self.assertTrue(validate(self.source,None,self.file)["original_text_exact"])
        with zipfile.ZipFile(self.file) as z:
            root=E.fromstring(z.read("EPUB/article.xhtml"))
            for i,b in enumerate(blocks,1):
                el=root.find(f".//*[@id='b{i}']")
                if "text" in b: self.assertEqual("".join(el.itertext()),b["text"])
                if "rows" in b: self.assertEqual([["".join(cell.itertext()) for cell in row] for row in el],b["rows"])
        damaged=self.corrupt(lambda root: setattr(root.find(".//*[@id='b4']"),"text","删节"))
        with self.assertRaises(ValueError): validate(self.source,None,damaged)

    def test_english_distinct_notes_and_round_trip(self):
        self.make_english()
        report=build(self.source,self.ann,self.file)
        self.assertEqual(report["sentence_notes"],5)
        self.assertEqual(report["word_notes"],3)
        self.assertTrue(report["round_trip_links"])
        with zipfile.ZipFile(self.file) as z:
            root=E.fromstring(z.read("EPUB/article.xhtml"))
            ids={e.get("id"):e for e in root.iter() if e.get("id")}
            for el in root.iter(q(X,"a")):
                if el.get(q(EP,"type"))=="noteref":
                    target=ids[el.get("href")[1:]]
                    self.assertEqual(target.get(q(EP,"type")),"footnote")
                    self.assertEqual(ids[target[1].get("href")[1:]],el)
            self.assertEqual(len([el for el in ids.values() if el.get(q(EP,"type"))=="noteref"]),8)
            self.assertNotRegex("".join(ids["article"].itertext()),r"[\u4e00-\u9fff]")
        damaged=self.corrupt(lambda root: root.find(".//*[@id='note-s-b2-1']")[1].set("href","#ref-s-b2-2"))
        with self.assertRaises(ValueError): validate(self.source,self.ann,damaged)
        damaged=self.corrupt(lambda root: root.find(".//*[@id='ref-w-b2-1']").set("href","#missing"))
        with self.assertRaises(ValueError): validate(self.source,self.ann,damaged)

    def test_annotations_reject_missing_or_repeated(self):
        blocks,a=self.make_english()
        for mutate in (
            lambda x: x["b2"]["sentences"].pop(),
            lambda x: x.pop("b3"),
            lambda x: x["b2"]["words"][0].update(offset=blocks[1]["text"].rindex("strait")),
            lambda x: x["b2"]["words"].append(copy.deepcopy(x["b2"]["words"][0])),
        ):
            b=copy.deepcopy(a)
            mutate(b)
            write_json(self.ann,b)
            with self.assertRaises(ValueError): build(self.source,self.ann,self.file)
            self.assertFalse(self.file.exists())

if __name__=="__main__":
    unittest.main(verbosity=2)
