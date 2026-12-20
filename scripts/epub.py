#!/usr/bin/env python3
"""Offline EPUB 3 builder and independent content/link validator. No network."""
import argparse
import datetime
import json
import re
import sys
import uuid
import zipfile
from pathlib import Path
from xml.etree import ElementTree as E

X = "http://www.w3.org/1999/xhtml"
EP = "http://www.idpf.org/2007/ops"
OP = "http://www.idpf.org/2007/opf"
DC = "http://purl.org/dc/elements/1.1/"
CT = "urn:oasis:names:tc:opendocument:xmlns:container"
E.register_namespace("epub", EP)
E.register_namespace("dc", DC)
TAGS = {"paragraph":"p", "heading":"h2", "quote":"blockquote",
        "caption":"p", "list-item":"p", "source-note":"p"}
MEDIA = {".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg",
         ".gif":"image/gif", ".svg":"image/svg+xml"}
MIME = b"application/epub+zip"

def q(ns, tag):
    return "{" + ns + "}" + tag

def check(condition, message):
    if not condition:
        raise ValueError(message)

def sub(parent, ns, tag, value=None, **attrs):
    node = E.SubElement(parent, q(ns, tag), attrs)
    node.text = value
    return node

def xml(root, ns):
    E.register_namespace("", ns)
    return E.tostring(root, encoding="utf-8", xml_declaration=True)

def html(lang, title):
    root = E.Element(q(X,"html"), {"lang":lang, "{http://www.w3.org/XML/1998/namespace}lang":lang})
    head = sub(root,X,"head")
    sub(head,X,"title",title)
    sub(head,X,"link",rel="stylesheet",href="style.css",type="text/css")
    return root, sub(root,X,"body")

def load_inputs(source, annotations):
    d = json.loads(source.read_text(encoding="utf-8"))
    a = json.loads(annotations.read_text(encoding="utf-8")) if annotations else {}
    for field in ("title","author","source_url","scope","rights"):
        check(isinstance(d.get(field),str) and d[field].strip(), "Missing "+field)
    check(d["source_url"].startswith(("https://","http://")), "Source URL required")
    check(d.get("language") in ("zh","en"), "language must be zh or en")
    check(isinstance(d.get("blocks"),list) and d["blocks"], "No source blocks")
    units = {}
    images = {}
    for i,b in enumerate(d["blocks"],1):
        k = f"b{i}"
        typ = b["type"]
        if typ in TAGS:
            check(isinstance(b.get("text"),str), "Missing text: "+k)
            units[k] = b["text"]
        elif typ == "table":
            rows = b["rows"]
            check(isinstance(rows,list) and rows and isinstance(rows[0],list) and rows[0], "Empty table")
            for r,row in enumerate(rows,1):
                check(isinstance(row,list) and len(row)==len(rows[0]), "Ragged table")
                for c,cell in enumerate(row,1):
                    check(isinstance(cell,str), "Table cell not a string")
                    units[f"{k}-r{r}-c{c}"] = cell
        elif typ == "figure":
            path = (source.parent / b["file"]).resolve()
            check(path.is_relative_to(source.parent.resolve()), "Image outside source directory")
            check(path.suffix.lower() in MEDIA, "Unsupported image format")
            check(isinstance(b.get("alt"),str) and b["alt"].strip(), "Figure needs alt")
            data = path.read_bytes()
            check(bool(data), "Empty image")
            if path.suffix.lower()==".svg":
                root = E.fromstring(data)
                check(root.tag == "{http://www.w3.org/2000/svg}svg", "Invalid SVG")
                for el in root.iter():
                    check(el.tag.rsplit("}",1)[-1].lower() not in ("script","foreignobject","style"), "Unsafe SVG element")
                    for attr,val in el.attrib.items():
                        local = attr.rsplit("}",1)[-1].lower()
                        check(not local.startswith("on"), "SVG event handler")
                        if local=="href":
                            check(val.startswith("#"), "SVG external resource")
                        for m in re.finditer(r"url\((.*?)\)", val, re.I):
                            check(m.group(1).strip().strip("'\"").startswith("#"), "SVG external resource")
            images[k] = (f"images/{k}{path.suffix.lower()}", data, MEDIA[path.suffix.lower()])
        else:
            raise ValueError("Unsupported block type: "+typ)
    check(isinstance(a,dict), "Annotations must be an object")
    if d["language"]=="zh":
        check(not a, "Chinese source must not have generated annotations")
    else:
        required = {k for k,t in units.items() if t.strip() and not re.fullmatch(r"[\d\s.,%+\-–—/:]+",t)}
        check(required <= set(a) <= set(units), "Missing/unknown annotation units: "+str((required-set(a)) | (set(a)-set(units))))
    notes = {}
    seen = set()
    for k,t in units.items():
        if k not in a:
            continue
        ann = a[k]
        sentences = ann["sentences"]
        check(isinstance(sentences,list) and sentences, "No sentences: "+k)
        check("".join(s["text"] for s in sentences)==t, "Sentence slices differ from source: "+k)
        pos = 0
        events = []
        for j,s in enumerate(sentences,1):
            value=s["text"]
            tr=s["translation"]
            check(value.strip() and isinstance(tr,str) and tr.strip(), "Empty sentence/translation")
            pos += len(value)
            end = pos - (len(value)-len(value.rstrip()))
            events.append((end, f"s-{k}-{j}", "sentence", tr, str(j)))
        for j,w in enumerate(ann.get("words",[]),1):
            term,off,meaning=w["term"],w["offset"],w["meaning"]
            check(isinstance(term,str) and term.strip() and isinstance(off,int) and off>=0 and t[off:off+len(term)]==term, "Word offset/term mismatch: "+k)
            check(isinstance(meaning,str) and meaning.strip(), "Empty word meaning")
            key=term.casefold()
            check(key not in seen, "Duplicate vocabulary note: "+term)
            seen.add(key)
            pattern = re.compile(r"(?<!\w)"+re.escape(term)+r"(?!\w)", re.I)
            first = next(((other,m.start()) for other,v in units.items() if (m:=pattern.search(v))),None)
            check(first==(k,off), "Vocabulary note not at first occurrence: "+term)
            events.append((off+len(term),f"w-{k}-{j}","word",term+" — "+meaning,"w"+str(j)))
        notes[k] = sorted(events,key=lambda e:(e[0],e[2]!="word",e[1]))
    return d,units,images,notes

def append_text(el,text):
    if len(el):
        last=el[-1]
        last.tail=(last.tail or "")+text
    else:
        el.text=(el.text or "")+text

def write_unit(el, key, text, notes):
    el.set("id",key)
    cursor=0
    for end,nid,kind,_,label in notes.get(key,[]):
        append_text(el,text[cursor:end])
        anchor=sub(el,X,"a",label,id="ref-"+nid,href="#note-"+nid)
        anchor.set(q(EP,"type"),"noteref")
        anchor.set("role","doc-noteref")
        anchor.set("class","noteref "+kind)
        cursor=end
    append_text(el,text[cursor:])

def build_content(d,units,images,notes):
    root,body=html(d["language"],d["title"])
    sub(body,X,"h1",d["title"],id="title")
    sub(body,X,"p",d["author"],id="author")
    meta=sub(body,X,"div",id="metadata")
    sub(meta,X,"p",d["scope"],id="scope")
    if d.get("publication"):
        sub(meta,X,"p",d["publication"],id="publication")
    sub(meta,X,"a",d["source_url"],href=d["source_url"],id="source-url")
    sub(meta,X,"p",d["rights"],id="rights")
    article=sub(body,X,"section",id="article")
    for i,b in enumerate(d["blocks"],1):
        k=f"b{i}"
        typ=b["type"]
        if typ in TAGS:
            el=sub(article,X,TAGS[typ],**{"class":typ})
            write_unit(el,k,units[k],notes)
        elif typ=="figure":
            f=sub(article,X,"figure",id=k)
            sub(f,X,"img",src=images[k][0],alt=b["alt"])
        elif typ=="table":
            tb=sub(article,X,"table",id=k)
            for r,row in enumerate(b["rows"],1):
                tr=sub(tb,X,"tr")
                for c,_ in enumerate(row,1):
                    key=f"{k}-r{r}-c{c}"
                    cell=sub(tr,X,"th" if r==1 and b.get("header") else "td")
                    write_unit(cell,key,units[key],notes)
    if any(notes.values()):
        foot=sub(body,X,"section",id="notes")
        sub(foot,X,"h2","阅读注释")
        for events in notes.values():
            for _,nid,kind,content,_ in events:
                aside=sub(foot,X,"aside",id="note-"+nid,role="doc-footnote")
                aside.set(q(EP,"type"),"footnote")
                sub(aside,X,"p",content,lang="zh")
                sub(aside,X,"a","返回原文",href="#ref-"+nid,role="doc-backlink")
    return xml(root,X)

def build_package(d,images):
    root=E.Element(q(OP,"package"),{"version":"3.0","unique-identifier":"book-id"})
    meta=sub(root,OP,"metadata")
    identity= str(uuid.uuid5(uuid.NAMESPACE_URL,d["source_url"]+"|"+d["scope"]))
    sub(meta,DC,"identifier","urn:uuid:"+identity,id="book-id")
    for field,tag in [("title","title"),("author","creator"),("language","language"),("source_url","source"),("rights","rights")]:
        sub(meta,DC,tag,d[field])
    sub(meta,OP,"meta",datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),property="dcterms:modified")
    man=sub(root,OP,"manifest")
    for id_,href,media,props in [("article","article.xhtml","application/xhtml+xml",None),
                                 ("nav","nav.xhtml","application/xhtml+xml","nav"),
                                 ("css","style.css","text/css",None)]:
        attrs={"id":id_,"href":href,"media-type":media}
        if props: attrs["properties"]=props
        sub(man,OP,"item",**attrs)
    for k,(href,_,media) in images.items():
        sub(man,OP,"item",id="image-"+k,href=href,**{"media-type":media})
    spine=sub(root,OP,"spine")
    sub(spine,OP,"itemref",idref="article")
    return xml(root,OP)

def build(source,annotations,output):
    d,units,images,notes=load_inputs(source,annotations)
    nav,b=html(d["language"],d["title"])
    n=sub(b,X,"nav",id="toc")
    n.set(q(EP,"type"),"toc")
    sub(n,X,"h1","Contents")
    ol=sub(n,X,"ol")
    sub(sub(ol,X,"li"),X,"a",d["title"],href="article.xhtml#title")
    if any(notes.values()):
        sub(sub(ol,X,"li"),X,"a","阅读注释",href="article.xhtml#notes")
    container=E.Element(q(CT,"container"),version="1.0")
    sub(sub(container,CT,"rootfiles"),CT,"rootfile",**{"full-path":"EPUB/package.opf","media-type":"application/oebps-package+xml"})
    css="body { line-height:1.55; } p { margin:.6em 0; white-space:pre-wrap; } blockquote { margin:1em; white-space:pre-wrap; } h2,th,td { white-space:pre-wrap; } img { max-width:100%; height:auto; } table { border-collapse:collapse; } td,th { border:1px solid; padding:.2em; } a.noteref { font-size:.75em; vertical-align:super; text-decoration:none; margin:0 .12em; } aside { margin:1em 0; }"
    output.parent.mkdir(parents=True,exist_ok=True)
    # Never leave a deliverable that failed validation.
    tmp=output.with_suffix(output.suffix+".tmp")
    try:
        with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr("mimetype",MIME,compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/container.xml",xml(container,CT))
            z.writestr("EPUB/package.opf",build_package(d,images))
            z.writestr("EPUB/article.xhtml",build_content(d,units,images,notes))
            z.writestr("EPUB/nav.xhtml",xml(nav,X))
            z.writestr("EPUB/style.css",css)
            for href,data,_ in images.values(): z.writestr("EPUB/"+href,data)
        result=validate(source,annotations,tmp)
        tmp.replace(output)
        return result
    finally:
        if tmp.exists(): tmp.unlink()

def validate(source,annotations,epub):
    d,units,images,notes=load_inputs(source,annotations)
    with zipfile.ZipFile(epub) as z:
        entries=z.infolist()
        check(entries and entries[0].filename=="mimetype" and entries[0].compress_type==zipfile.ZIP_STORED and z.read("mimetype")==MIME,"Invalid EPUB mimetype")
        check(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Duplicate or damaged ZIP entries")
        check(all(not n.startswith("/") and ".." not in Path(n).parts for n in z.namelist()),"Unsafe ZIP entry")
        container=E.fromstring(z.read("META-INF/container.xml"))
        rf=container.find(".//"+q(CT,"rootfile"))
        check(rf is not None and rf.get("full-path")=="EPUB/package.opf","Broken container")
        op=E.fromstring(z.read("EPUB/package.opf"))
        check(op.get("version")=="3.0","Not EPUB 3")
        manifest={el.get("id"):el for el in op.findall(".//"+q(OP,"item"))}
        check({"article","nav","css"}<=manifest.keys() and manifest["nav"].get("properties")=="nav","Invalid manifest/nav")
        check({el.get("href") for el in manifest.values()}=={"article.xhtml","nav.xhtml","style.css"}|{v[0] for v in images.values()},"Wrong manifest assets")
        check(all("EPUB/"+el.get("href") in z.namelist() for el in manifest.values()),"Missing manifest file")
        check([el.get("idref") for el in op.findall(".//"+q(OP,"itemref"))]==["article"],"Invalid spine")
        for field,tag in [("title","title"),("author","creator"),("language","language"),("source_url","source"),("rights","rights")]:
            check(op.find(".//"+q(DC,tag)).text==d[field],"Lost metadata: "+field)
        root=E.fromstring(z.read("EPUB/article.xhtml"))
        nav=E.fromstring(z.read("EPUB/nav.xhtml"))
        ids={}
        for el in root.iter():
            check(el.tag not in {q(X,"script"),q(X,"iframe")} and not any(k.lower().startswith("on") for k in el.attrib),"Script or event handler in EPUB")
            id_=el.get("id")
            if id_:
                check(id_ not in ids,"Duplicate ID: "+id_)
                ids[id_]=el
        for field,ident in [("title","title"),("author","author"),("scope","scope"),("source_url","source-url"),("rights","rights")]+([("publication","publication")] if d.get("publication") else []):
            check("".join(ids[ident].itertext())==d[field],"Changed visible metadata: "+field)
        check(ids["source-url"].get("href")==d["source_url"],"Wrong source link")
        article=ids["article"]
        check([e.get("id") for e in article]==[f"b{i}" for i in range(1,len(d["blocks"])+1)],"Missing, added or reordered blocks")
        for i,b in enumerate(d["blocks"],1):
            k=f"b{i}"
            el=ids[k]
            typ=b["type"]
            if typ in TAGS:
                check(el.tag==q(X,TAGS[typ]) and el.get("class")==typ,"Changed block type: "+k)
            elif typ=="figure":
                href,data,_=images[k]
                check(el.tag==q(X,"figure") and len(el)==1 and el[0].tag==q(X,"img") and el[0].get("src")==href and el[0].get("alt")==b["alt"] and z.read("EPUB/"+href)==data,"Figure changed: "+k)
            elif typ=="table":
                check(el.tag==q(X,"table") and len(el)==len(b["rows"]),"Table row mismatch")
                for r,(tr,row) in enumerate(zip(el,b["rows"]),1):
                    check(tr.tag==q(X,"tr") and len(tr)==len(row),"Table cell mismatch")
                    for c,cell in enumerate(tr,1):
                        check(cell.get("id")==f"{k}-r{r}-c{c}" and cell.tag==q(X,"th" if r==1 and b.get("header") else "td"),"Changed table structure")
        checked=set()
        sentence_count=word_count=0
        for k,t in units.items():
            el=ids[k]
            actual=el.text or ""
            observed=[]
            for a in el:
                check(a.tag==q(X,"a") and a.get(q(EP,"type"))=="noteref" and a.get("role")=="doc-noteref" and len(a)==0,"Unexpected child in original text: "+k)
                observed.append((len(actual),a))
                actual+=a.tail or ""
            check(actual==t,"Original text changed: "+k)
            expected=notes.get(k,[])
            check(len(observed)==len(expected),"Wrong note count: "+k)
            for (pos,anchor),(end,nid,kind,content,label) in zip(observed,expected):
                ref="ref-"+nid
                note="note-"+nid
                check(pos==end and anchor.get("id")==ref and anchor.get("href")=="#"+note and anchor.text==label,"Wrong anchor or placement: "+ref)
                target=ids.get(note)
                check(target is not None and target.tag==q(X,"aside") and target.get(q(EP,"type"))=="footnote" and target.get("role")=="doc-footnote","Missing native footnote: "+note)
                check(len(target)==2 and target[0].tag==q(X,"p") and target[0].text==content and not len(target[0]),"Changed footnote: "+note)
                check(target[1].tag==q(X,"a") and target[1].get("href")=="#"+ref and target[1].get("role")=="doc-backlink","Missing reciprocal return: "+note)
                checked.update((ref,note))
                if kind=="sentence": sentence_count+=1
                else: word_count+=1
        actual_notes={el.get("id") for el in root.iter() if el.get(q(EP,"type")) in ("noteref","footnote")}
        check(checked==actual_notes,"Extra or unlinked notes")
        for a in root.iter(q(X,"a")):
            href=a.get("href","")
            if href.startswith("#"): check(href[1:] in ids,"Broken local link: "+href)
            else: check(a.get("id")=="source-url" and href==d["source_url"],"Unexpected external link")
        for a in nav.iter(q(X,"a")):
            href=a.get("href","")
            check(href.startswith("article.xhtml#") and href.split("#",1)[1] in ids,"Broken nav link")
        check(any(el.get(q(EP,"type"))=="toc" for el in nav.iter(q(X,"nav"))),"Missing TOC")
        return {"text_units":len(units),"sentence_notes":sentence_count,"word_notes":word_count,"figures":len(images),"original_text_exact":True,"round_trip_links":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    s=p.add_subparsers(dest="command",required=True)
    for name in ("build","validate"):
        c=s.add_parser(name)
        c.add_argument("--source",required=True,type=Path)
        c.add_argument("--annotations",type=Path)
        c.add_argument("--output" if name=="build" else "--epub",required=True,type=Path)
    args=p.parse_args()
    try:
        result=(build(args.source,args.annotations,args.output) if args.command=="build" else validate(args.source,args.annotations,args.epub))
        print(json.dumps(result,ensure_ascii=False))
    except (ValueError,KeyError,TypeError,AttributeError,OSError,zipfile.BadZipFile,E.ParseError) as exc:
        print("FAILED: "+str(exc),file=sys.stderr)
        return 1
    return 0

if __name__=="__main__":
    sys.exit(main())
