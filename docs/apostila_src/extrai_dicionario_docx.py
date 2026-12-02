# -*- coding: utf-8 -*-
"""Extrai parágrafos e tabelas (célula a célula) de um .docx para JSON, no formato das fontes da apostila."""
import json, sys, zipfile, os
import xml.etree.ElementTree as ET
sys.stdout.reconfigure(encoding="utf-8")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
def texto(p): return "".join(t.text or "" for t in p.iter(W + "t"))
def extrai(arq):
    corpo = ET.fromstring(zipfile.ZipFile(arq).read("word/document.xml")).find(W + "body"); out = []
    for el in corpo:
        if el.tag == W + "p":
            t = texto(el)
            if t.strip(): out.append({"tipo": "p", "texto": t})
        elif el.tag == W + "tbl":
            out.append({"tipo": "tabela", "linhas": [[[texto(p) for p in tc.iter(W + "p")] for tc in tr.findall(W + "tc")] for tr in el.findall(W + "tr")]})
    return out
if __name__ == "__main__":
    j = extrai(sys.argv[1]); json.dump(j, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("blocos:", [(b["tipo"], len(b.get("linhas", [])) or b["texto"][:50]) for b in j][:12])
