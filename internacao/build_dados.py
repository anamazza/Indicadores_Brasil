# -*- coding: utf-8 -*-
"""
Consolida os dados do Painel de Internação 2026 (indicadores de internação obstétrica e neonatal,
2019 a 2025) — mesma família do Painel NV 2026 e do Painel de Mortalidade 2026.

  1. DADOS  - uma entrada por maternidade com os blocos do dossiê, espelhando os 21 slides da
              apresentação de internação (gera_deck_v4.py): internações obstétricas, motivos,
              interrupção prevista em lei, AMIU, acompanhante, CPN, assistência ao parto, MMG por
              causas e por manejo, ocupação/permanência na obstetrícia, internações neonatais, causas,
              UTI neonatal, morbidade neonatal e ocupação/permanência na UTIN.
              Fonte: ../Extracao_SIH/saida/planilhas_corrigidas_v3.json (114 unidades, regras
              aprovadas pela coordenação em 09/09/2026 — as mesmas dos decks) + planilhas_adicionais_*.json
              (unidades avulsas pedidas depois: PE em 12/09, MA/CE/SP em 23/09).
              Metadados da unidade (nome, UF, território, coordenadas, grupo): painel NV (leitura),
              lista oficial por grupo de 09/09/2026 e EXTRA_META para quem não está no painel NV.
  2. PONTOS - estabelecimentos de contexto do mapa de unidades (>=480 partos/ano, SIH/AIH 2025),
              lidos do painel NV.
  3. cnes_dados.json - ficha CNES + habilitações: copiadas dos painéis NV e de mortalidade para as
              unidades em comum e buscadas na API oficial para as demais.

Saída: dados_internacao.js (const DADOS / PONTOS) e cnes_dados.json.
Uso:   py build_dados.py            (depois: py montar_painel.py)
"""
import csv, json, os, re, sys, time, unicodedata, urllib.request
from datetime import date

sys.stdout.reconfigure(encoding="utf-8")
BASE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(BASE)                                   # "Projeto Apresentações Internação"
DOCS = os.path.dirname(PROJ)                                   # "Documentos"
SAIDA_SIH = os.path.join(PROJ, "Extracao_SIH", "saida")
FONTES = [                                                     # (arquivo, data da tabulação)
    (os.path.join(SAIDA_SIH, "planilhas_corrigidas_v3.json"), "2026-09-10"),
    (os.path.join(SAIDA_SIH, "planilhas_adicionais_pe.json"), "2026-09-12"),
    (os.path.join(SAIDA_SIH, "planilhas_adicionais_ma_ce_sp.json"), "2026-09-23"),
    # 13/11/2026: igualação das unidades entre os painéis (pedido da coordenação). A Unidade Hospitalar de Iauareté
    # (2717387/AM) não tem nenhuma AIH no SIH de 2019 a 2026 (Extracao_SIH/68_unidade_iauarete.py): entra com a marca
    # "semSIH" - contagens do SIH = 0, taxas e percentuais do SIH sem valor, linhas do SINASC calculadas.
    (os.path.join(SAIDA_SIH, "planilhas_adicionais_iauarete.json"), "2026-11-13"),
    # 21/11/2026: Hospital de Clínicas de Porto Alegre (2237601) e Hospital Materno Infantil Dr Joaquim Sampaio (2415844),
    # do grupo QUALINEO 3, incluídos na lista de maternidades por grupo de 21/11/2026 (74_unidades_adicionais_rs_ba.py)
    (os.path.join(SAIDA_SIH, "planilhas_adicionais_rs_ba.json"), "2026-11-21"),
]
# 21/11/2026 (coordenação): saem dos painéis a Unidade Hospitalar de Iauareté (2717387/AM) e o Hospital Dr. Claudionor
# Couto Roriz (2495279/RO), que não constam da lista de maternidades por grupo de 21/11/2026.
# 22/12/2026 (coordenação): saem também o Hospital Geral de Bonsucesso (2269880/RJ), o Hospital Municipal Desembargador
# Leal Junior (2268922/RJ) e o Hospital Regional Adamastor Teixeira de Oliveira (2798484/RO).
EXCLUIR = {"2717387", "2495279", "2269880", "2268922", "2798484"}
LISTA_OFICIAL = os.path.join(DOCS, "Mortalidade Indicadores", "lista_oficial_2026-11-21.csv")   # antes, lista_oficial_116.csv (09/09/2026)
PAINEL_NV = os.path.join(DOCS, "Pojeto Apresentações NV_2026", "Painel_2026_Novo")   # leitura apenas
NV_DADOS = os.path.join(PAINEL_NV, "dados_nv2026.js")
NV_CNES = os.path.join(PAINEL_NV, "cnes_dados.json")
MORT_CNES = os.path.join(DOCS, "Mortalidade Indicadores", "Painel_Mortalidade", "cnes_dados.json")

ANOS = list(range(2019, 2027))
PRELIMINARES = [2025, 2026]         # 2025: competências até jun/2026; 2026 (1º semestre): competências até ago/2026
PARCIAIS = [2026]                   # períodos incompletos: fora das tendências; números absolutos não comparáveis
# 18/10/2026: 1º semestre de 2026 = internações com data de internação de janeiro a junho de 2026, tabuladas com as
# regras v3 (tabula_periodo.py, gerado a partir do 55_tabula_114_v3.py) a partir dos RD/SP de 2601 a 2608 e dos
# leitos LT de 2601 a 2606; linhas do SINASC (VBAC, induzido, CPAV) do SINASC 2026 preliminar (passo 11 do projeto NV).
PERIODOS = {"2026": {"rotulo": "1º sem. 2026", "meses": list(range(1, 7)),
                     "descricao": "internações de janeiro a junho de 2026, pela data de internação, com as AIH apresentadas até a competência de agosto de 2026",
                     "completude": "medido em 2025, esse recorte (AIH até agosto do mesmo ano) já continha de 97,5% a 99,6% das internações do semestre, conforme a UF; o restante entra nas competências seguintes",
                     "fonte": "SIH/SUS RD e SP até 2026-08 (FTP do DATASUS, arquivos de 06/09/2026), CNES-LT 2026-01 a 2026-06 e SINASC 2026 preliminar (OpenDataSUS, 02/10/2026)",
                     "extraidoEm": "2026-10-18"}}
TAB_PERIODO = os.path.join(SAIDA_SIH, "tabulacao_2026S1")
P11_PERIODO = os.path.join(DOCS, "Pojeto Apresentações NV_2026", "Extracao_SINASC", "saida", "perfil_obstetrico_novos_2026S1.json")
LINHAS_SINASC = {"Porcentagem de nascidos vivos por partos vaginais pós-cesariana": ("vbac", "sem99"),
                 "Porcentagem de nascidos vivos com trabalho de parto induzido": ("induzido", None),
                 "Porcentagem de nascidos vivos com condições potencialmente ameaçadoras à vida": ("cpav", None)}

UF_NOME = {"AC":"Acre","AL":"Alagoas","AM":"Amazonas","AP":"Amapá","BA":"Bahia","CE":"Ceará",
           "DF":"Distrito Federal","ES":"Espírito Santo","GO":"Goiás","MA":"Maranhão","MG":"Minas Gerais",
           "MS":"Mato Grosso do Sul","MT":"Mato Grosso","PA":"Pará","PB":"Paraíba","PE":"Pernambuco",
           "PI":"Piauí","PR":"Paraná","RJ":"Rio de Janeiro","RN":"Rio Grande do Norte","RO":"Rondônia",
           "RR":"Roraima","RS":"Rio Grande do Sul","SC":"Santa Catarina","SE":"Sergipe","SP":"São Paulo",
           "TO":"Tocantins"}
REGIAO_UF = {}
for reg, ufs in {"Norte":["AC","AM","AP","PA","RO","RR","TO"],"Nordeste":["AL","BA","CE","MA","PB","PE","PI","RN","SE"],
                 "Centro-Oeste":["DF","GO","MS","MT"],"Sudeste":["ES","MG","RJ","SP"],"Sul":["PR","RS","SC"]}.items():
    for u in ufs: REGIAO_UF[u] = reg

# unidades fora do painel NV: metadados de território (como no painel de mortalidade)
EXTRA_META = {
    "2711613": {"nome": "CISAM - Centro Integrado de Saúde Amaury de Medeiros", "uf": "PE",
                "territorio": {"municipio": "Recife", "regiao_saude": "I REGIÃO DE SAÚDE",
                               "macro": "METROPOLITANA", "uf": "Pernambuco"}},
    "7958838": {"nome": "Hospital da Mulher do Recife", "uf": "PE",
                "territorio": {"municipio": "Recife", "regiao_saude": "I REGIÃO DE SAÚDE",
                               "macro": "METROPOLITANA", "uf": "Pernambuco"}},
}
# FAMEMA: a planilha v3 usa o CNES 2025507 (o mesmo do painel NV); a lista oficial, o 2025523
ALIAS_OFICIAL = {"2025507": "2025523"}

# ----------------------------------------------------------------------------- blocos do dossiê
# (bloco, rótulo curto no painel, rótulo exato na planilha v3, formato)
MAPA = [
    ("obst_n",     "Internações obstétricas (nº)",                     "Número de internações obstétricas", "int"),
    ("motivos",    "Partos",                                           "Distribuição percentual das internações obstétricas por motivos de internação - Parto", "pct"),
    ("motivos",    "Abortos",                                          "Distribuição percentual das internações obstétricas por motivos de internação - Aborto", "pct"),
    ("motivos",    "Intercorrências clínicas",                         "Distribuição percentual das internações obstétricas por motivos de internação - Intercorrências Clínicas", "pct"),
    ("motivos",    "Outros motivos",                                   "Distribuição percentual das internações obstétricas por motivos de internação - Outros", "pct"),
    ("aborto_legal", "Internações para interrupção da gestação prevista em lei (nº)", "Número de internações obstétricas para assistência ao aborto legal", "int"),
    ("amiu",       "AMIU entre os procedimentos de esvaziamento uterino (%)", "Porcentagem de AMIU dentre procedimentos de esvaziamento uterino", "pct"),
    ("acomp",      "Internações que resultaram em parto",              "Porcentagem de internações que resultaram em parto com presença de acompanhante", "pct"),
    ("acomp",      "Parto vaginal",                                    "Porcentagem de internações para assistência ao parto vaginal com presença de acompanhante", "pct"),
    ("acomp",      "Cesariana",                                        "Porcentagem de internações para cesariana com presença de acompanhante", "pct"),
    ("acomp",      "Aborto",                                           "Porcentagem de internações para aborto com presença de acompanhante", "pct"),
    ("cpn",        "Partos no Centro de Parto Normal (nº)",            "Número de partos em Centro de Parto Normal", "int"),
    ("parto",      "Nascidos vivos por parto vaginal após cesariana anterior (%)", "Porcentagem de nascidos vivos por partos vaginais pós-cesariana", "pct"),
    ("parto",      "Analgesia nas internações para parto vaginal (%)", "Porcentagem de realização de analgesia em internações para partos vaginais", "pct"),
    ("parto",      "Nascidos vivos com trabalho de parto induzido (%)", "Porcentagem de nascidos vivos com trabalho de parto induzido", "pct"),
    # morbidade materna grave: desde 14/11/2026 não vem mais da planilha (regra do OOBr); ver o passo 3e
    ("ocup_obst",  "Taxa de ocupação dos leitos obstétricos (%)",      "Taxa de Ocupação - Obstétricas", "pct"),
    ("tmp_obst",   "Geral",                                            "Tempo médio de permanência - geral", "dias"),
    ("tmp_obst",   "Parto vaginal",                                    "Tempo médio de permanência - parto vaginal", "dias"),
    ("tmp_obst",   "Cesariana",                                        "Tempo médio de permanência - cesariana", "dias"),
    ("tmp_obst",   "Aborto",                                           "Tempo médio de permanência - aborto", "dias"),
    ("tmp_obst",   "Intercorrências clínicas",                         "Tempo médio de permanência - intercorrências clínicas", "dias"),
    ("neo_n",      "Internações neonatais (nº)",                       "Número de internações neonatais", "int"),
    ("neo_utin",   "Internações neonatais em UTI neonatal (%)",        "Porcentagem de internações neonatais em UTI neonatal", "pct"),
    ("morb_neo",   "Recém-nascidos com condições potencialmente ameaçadoras à vida (%)", "Porcentagem de nascidos vivos com condições potencialmente ameaçadoras à vida", "pct"),
    ("ocup_utin",  "Taxa de ocupação da UTI neonatal (%)",             "Taxa de Ocupação - UTI neonatal", "pct"),
    ("tmp_utin",   "Tempo médio de permanência na UTI neonatal (dias)", "Tempo médio de permanência - UTI neonatal", "dias"),
]
CAUSAS_NEO = ["Asfixia/Hipóxia", "Infecções perinatais", "Transtornos cardiovasculares perinatais",
              "Afecções respiratórias do RN", "Condições relacionadas a fatores maternos",
              "Prematuridade e baixo peso ao nascer", "Transtornos metabólicos e endócrinos",
              "Anomalias congênitas", "Causas mal definidas", "Outras afecções do período perinatal", "Demais causas"]
for c in CAUSAS_NEO:
    MAPA.append(("neo_causas", c, "Distribuição percentual das internações neonatais por grupos de causas - " + c, "pct"))


def norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").upper().strip()


def to_num(v):
    if v is None or v == "":
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if f != f:
        return None
    return int(f) if f.is_integer() else round(f, 2)


def titulo_nome(s):
    minus = {"DE", "DA", "DO", "DAS", "DOS", "E", "DR", "DRA", "N", "SRA"}
    out = []
    for p in str(s).split():
        pu = norm(p)
        if pu in {"DR", "DRA"}: out.append(pu.capitalize() + "."); continue
        if pu in {"IMIP", "HCFAMEMA", "CISAM", "HGCC", "HGF", "HRSM", "HRT", "HUCAM", "HEMU", "HMDLJ", "UFPEL",
                  "UFPR", "UFRJ", "UFTM", "UFMA", "SES", "AP", "RJ", "HC", "MVFA", "HMIB", "HGA"}:
            out.append(pu); continue
        if pu in minus and out: out.append(p.lower()); continue
        out.append(p.capitalize())
    return " ".join(out)


# ----------------------------------------------------------------------------- 1. painel NV (leitura)
def carrega_nv():
    js = open(NV_DADOS, encoding="utf-8").read()
    dados = json.loads(re.search(r"const DADOS = (\{.*?\});\nconst PONTOS", js, re.S).group(1))
    pontos = json.loads(re.search(r"const PONTOS = (\[.*?\]);", js, re.S).group(1))
    cnes = json.load(open(NV_CNES, encoding="utf-8")) if os.path.exists(NV_CNES) else {}
    return {m["cnes"]: m for m in dados["maternidades"]}, pontos, cnes


nv, pontos_nv, cnes_nv = carrega_nv()
cnes_mort = json.load(open(MORT_CNES, encoding="utf-8")) if os.path.exists(MORT_CNES) else {}
print(f"[1] painel NV lido: {len(nv)} unidades, {len(pontos_nv)} pontos de contexto, {len(cnes_nv) - 1} fichas CNES "
      f"(+ {len(cnes_mort) - 1 if cnes_mort else 0} do painel de mortalidade)")

# ----------------------------------------------------------------------------- 2. lista oficial
oficial = {}
with open(LISTA_OFICIAL, encoding="utf-8-sig") as fh:
    for r in csv.DictReader(fh):
        c = re.sub(r"\D", "", r["cnes"]).zfill(7)
        oficial[c] = {"tipo": r["tipo"].strip().upper(), "nome": r["nome"].strip(), "uf": r["uf"].strip(),
                      "municipio": r["municipio"].strip()}
print(f"[2] lista oficial: {len(oficial)} CNES")


def conjuntos_de(tipo):
    t = norm(tipo)
    out = []
    if "APOIADA" in t: out.append("apoiada")
    if "EBSERH" in t: out.append("ebserh")
    if "QUALINEO" in t: out.append("qualineo")
    return out or ["apoiada"]


# ----------------------------------------------------------------------------- 3. planilhas (JSON v3 + adicionais)
plan = {}          # cnes -> {"nome", "planilha", "linhas": {rotulo: valores}, "tabuladoEm"}
for arq, data_tab in FONTES:
    if not os.path.exists(arq):
        print(f"    [aviso] fonte ausente, pulando: {os.path.basename(arq)}"); continue
    j = json.load(open(arq, encoding="utf-8"))
    for cnes, u in j.items():
        cnes = cnes.zfill(7)
        if cnes in plan:
            print(f"    [aviso] {cnes} repetido em {os.path.basename(arq)} — mantida a primeira fonte"); continue
        plan[cnes] = {"nome": u["nome"], "planilha": u["planilha"], "tabuladoEm": data_tab, "semSIH": bool(u.get("semSIH")),
                      "linhas": {l["rotulo"].strip(): [to_num(v) for v in l["valores"]] for l in u["linhas"]}}
print(f"[3] {len(plan)} unidades com planilha de internação")

# ----------------------------------------------------------------------------- 3b. coluna do 1º semestre de 2026
tab26 = {}
for arq in sorted(glob_json := [os.path.join(TAB_PERIODO, f) for f in os.listdir(TAB_PERIODO) if f.endswith(".json")]) if os.path.isdir(TAB_PERIODO) else []:
    j = json.load(open(arq, encoding="utf-8"))
    for cnes, linhas in j["unidades"].items():
        tab26[cnes.zfill(7)] = {rot.strip(): vals[0] for rot, vals in linhas.items()}
p11 = json.load(open(P11_PERIODO, encoding="utf-8")) if os.path.exists(P11_PERIODO) else {}
sem_tab, n_sinasc = [], 0
for cnes, u in plan.items():
    t26 = tab26.get(cnes)
    if t26 is None and not u.get("semSIH"):
        sem_tab.append(cnes)
    e11 = p11.get(cnes) or p11.get({"2025507": "2025523"}.get(cnes, ""))
    for rot, vals in u["linhas"].items():
        v = None
        if rot in LINHAS_SINASC:
            g, var = LINHAS_SINASC[rot]
            if e11:
                x = e11[g][var][0] if var else e11[g][0]
                v = None if x is None else round(float(x), 2); n_sinasc += 1
        elif t26 is not None:
            v = to_num(t26.get(rot))
        elif u.get("semSIH") and rot.startswith("Número"):
            v = 0                      # nenhuma AIH também em 2026 (arquivos RD até ago/2026)
        u["linhas"][rot] = list(vals[:7]) + [v]
print(f"[3b] coluna 1º sem. 2026: {len(tab26)} unidades tabuladas ({len(sem_tab)} sem tabulação: {sem_tab}), "
      f"{n_sinasc} linhas do SINASC preenchidas")
PERIODOS["2026"]["unidadesSemDados"] = sem_tab

# ----------------------------------------------------------------------------- 3c. motivos de internação em números absolutos
# (13/11/2026, pedido da coordenação) A tabulação guarda o total de internações obstétricas e os quatro percentuais
# com 2 casas, calculados como round(100 * n / total, 2). Para cada unidade e período, procuram-se os inteiros que
# reproduzem exatamente os quatro percentuais e somam o total. Quando o conjunto é único, o número é exato. Em
# unidades com mais de 10 mil internações no ano pode haver mais de um conjunto: nesses casos vale a recontagem nos
# microdados do SIH, com as mesmas regras, gravada em saida/motivos_absolutos/<UF>.json por
# Extracao_SIH/67_motivos_absolutos.py. Sem conjunto único e sem recontagem, a montagem para e diz o que rodar.
import itertools, math
MOT_LINHAS = [("Parto", "Distribuição percentual das internações obstétricas por motivos de internação - Parto"),
              ("Aborto", "Distribuição percentual das internações obstétricas por motivos de internação - Aborto"),
              ("Intercorrências Clínicas", "Distribuição percentual das internações obstétricas por motivos de internação - Intercorrências Clínicas"),
              ("Outros", "Distribuição percentual das internações obstétricas por motivos de internação - Outros")]
MOT_CURTO = ["Partos", "Abortos", "Intercorrências clínicas", "Outros motivos"]
recontagem = {}
_pasta_mot = os.path.join(SAIDA_SIH, "motivos_absolutos")
for _f in sorted(os.listdir(_pasta_mot)) if os.path.isdir(_pasta_mot) else []:
    if _f.endswith(".json"):
        for _c, _por_ano in json.load(open(os.path.join(_pasta_mot, _f), encoding="utf-8"))["contagens"].items():
            recontagem.setdefault(_c.zfill(7), {}).update(_por_ano)
mot_stats = {"conjunto único": 0, "recontagem nos microdados": 0, "sem dado": 0, "total zero": 0}
mot_pendentes = []


def motivos_abs(cnes):
    """4 séries (uma por motivo) com o número absoluto em cada período, ou None onde não há dado."""
    linhas = plan[cnes]["linhas"]
    tot = linhas.get("Número de internações obstétricas")
    pcts = [linhas.get(rot) for _k, rot in MOT_LINHAS]
    out = [[None] * len(ANOS) for _ in MOT_LINHAS]
    if tot is None or any(p is None for p in pcts):
        return out
    for a, ano in enumerate(ANOS):
        t = tot[a] if a < len(tot) else None
        ps = [p[a] if a < len(p) else None for p in pcts]
        if t is None:
            mot_stats["sem dado"] += 1
            continue
        t = int(t)
        if t == 0:                           # sem internações obstétricas no período: zero em todos os motivos
            mot_stats["total zero"] += 1
            for k in range(4):
                out[k][a] = 0
            continue
        if any(x is None for x in ps):
            mot_stats["sem dado"] += 1
            continue
        cands = [[n for n in range(max(0, math.floor(p * t / 100.0) - 2), math.ceil(p * t / 100.0) + 3)
                  if round(100.0 * n / t, 2) == p] for p in ps]
        sols = [c for c in itertools.product(*cands) if sum(c) == t]
        rec = recontagem.get(cnes, {}).get(str(ano))
        escolha = None
        if rec is not None:
            ns = tuple(rec[k] for k, _rot in MOT_LINHAS)
            if rec.get("obst") == t and ns in sols:
                escolha = ns
                mot_stats["recontagem nos microdados"] += 1
            else:
                print(f"    [aviso] recontagem de {cnes} em {ano} não reproduz o painel (total {t}, recontagem {rec}); ignorada")
        if escolha is None and len(sols) == 1:
            escolha = sols[0]
            mot_stats["conjunto único"] += 1
        if escolha is None:
            mot_pendentes.append((cnes, ano, t, len(sols)))
            continue
        for k in range(4):
            out[k][a] = escolha[k]
    return out


# ----------------------------------------------------------------------------- 3d. causas das internações neonatais em números absolutos
# (14/11/2026, pedido da coordenação: mesmo formato da tabela de motivos) A tabulação guarda o total de internações
# neonatais e o percentual de cada grupo de causas com 2 casas, calculado como round(100 * n / total, 2). Para cada
# unidade e período, procura-se em cada grupo o inteiro que reproduz o percentual; o conjunto vale quando é único e
# soma o total. Com menos de 10 mil internações no período só existe um inteiro por percentual. Se algum período
# ficar sem conjunto único, a montagem para: não há recontagem pronta para este bloco e o número não é estimado.
NEO_LINHAS = [(curto, rot) for bloco, curto, rot, fmt in MAPA if bloco == "neo_causas"]
neo_stats = {"conjunto único": 0, "sem dado": 0, "total zero": 0}
neo_pendentes = []


def causas_neo_abs(cnes):
    """Uma série por grupo de causas com o número absoluto em cada período, ou None onde não há dado."""
    linhas = plan[cnes]["linhas"]
    tot = linhas.get("Número de internações neonatais")
    pcts = [linhas.get(rot) for _curto, rot in NEO_LINHAS]
    out = [[None] * len(ANOS) for _ in NEO_LINHAS]
    if tot is None or any(p is None for p in pcts):
        return out
    for a, ano in enumerate(ANOS):
        t = tot[a] if a < len(tot) else None
        ps = [p[a] if a < len(p) else None for p in pcts]
        if t is None:
            neo_stats["sem dado"] += 1
            continue
        t = int(t)
        if t == 0:                           # sem internações neonatais no período: zero em todos os grupos
            neo_stats["total zero"] += 1
            for k in range(len(NEO_LINHAS)):
                out[k][a] = 0
            continue
        if any(x is None for x in ps):
            neo_stats["sem dado"] += 1
            continue
        cands = [[n for n in range(max(0, math.floor(p * t / 100.0) - 2), math.ceil(p * t / 100.0) + 3)
                  if round(100.0 * n / t, 2) == p] for p in ps]
        if all(len(c) == 1 for c in cands) and sum(c[0] for c in cands) == t:
            neo_stats["conjunto único"] += 1
            for k, c in enumerate(cands):
                out[k][a] = c[0]
        else:
            neo_pendentes.append((cnes, ano, t, [len(c) for c in cands]))
    return out


# ----------------------------------------------------------------------------- 3e. morbidade materna grave conforme a literatura
# (14/11/2026, pedido da coordenação: "siga esta literatura") Casos pelos 22 critérios da OMS para condições
# potencialmente ameaçadoras à vida operacionalizados no SIH/SUS por Domingues et al. (PLoS One 2026), sobre as
# internações obstétricas de mulheres de 10 a 49 anos por episódio de cuidado (Domingues et al., Epidemiol Serv Saude
# 2024). Calculado por Extracao_SIH/71_mmg_literatura.py (uma UF por arquivo em saida/mmg_literatura/). Substitui o
# bloco anterior (script do OOBr sobre o universo de 10 a 59 anos, com 7 grupos de causa e 4 linhas de manejo).
MMG_REFERENCIAS = [
    "Domingues RMSM, Dias MAB, Guillen LCT, Pinheiro RS, Saraceni V, Coeli CM. Operationalization of Severe Maternal "
    "Morbidity surveillance in administrative databases of the Brazilian public and private health systems: Brazil "
    "2015-2022. PLoS One. 2026;21(4):e0331544. https://doi.org/10.1371/journal.pone.0331544",
    "Domingues RMSM, Meijinhos LS, Guillen LCT, Dias MAB, Saraceni V, Pinheiro RS, Paiva NS, Coeli CM. Estudo de "
    "validação das internações obstétricas no Sistema de Informações Hospitalares do Sistema Único de Saúde para a "
    "vigilância da morbidade materna: Brasil, 2021-2022. Epidemiol Serv Saude. 2024;33:e20231252. "
    "https://doi.org/10.1590/S2237-96222024v33e20231252.pt",
]
_pasta_mmg = os.path.join(SAIDA_SIH, "mmg_literatura")
mmg_lit, MMG_GRUPOS, MMG_CRITERIOS = {}, None, None
for _f in sorted(os.listdir(_pasta_mmg)) if os.path.isdir(_pasta_mmg) else []:
    if not _f.endswith(".json"):
        continue
    _j = json.load(open(os.path.join(_pasta_mmg, _f), encoding="utf-8"))
    _meta = _j.pop("_meta")
    if MMG_GRUPOS is None:
        MMG_GRUPOS, MMG_CRITERIOS = _meta["grupos"], _meta["criterios"]
    elif (MMG_GRUPOS, MMG_CRITERIOS) != (_meta["grupos"], _meta["criterios"]):
        sys.exit(f"ERRO: {_f} foi calculado com outra lista de critérios; refaça o 71_mmg_literatura.py")
    for _c, _por_ano in _j.items():
        mmg_lit[_c.zfill(7)] = _por_ano
sem_mmg = sorted(c for c in plan if c not in mmg_lit)
if sem_mmg or not MMG_CRITERIOS:
    sys.exit(f"ERRO: morbidade materna grave sem cálculo para {sem_mmg or 'todas as unidades'}. "
             "Rode Extracao_SIH/70_sp_atos_mmg.py e 71_mmg_literatura.py.")


def blocos_mmg(cnes):
    """Blocos de morbidade materna grave: casos sobre as internações obstétricas e, sobre os casos, os 4 grupos e os
    22 critérios (um caso pode ter mais de um critério)."""
    por_ano = mmg_lit[cnes]
    conta = lambda chave: [int(por_ano.get(str(a), {}).get(chave, 0)) for a in ANOS]
    pct = lambda num, den: [round(100.0 * n / d, 2) if d else None for n, d in zip(num, den)]
    obst, casos = conta("obst"), conta("mmg")
    bl = {"mmg_obst_n": [["Internações obstétricas de mulheres de 10 a 49 anos (nº)", obst, "int"]],
          "mmg_n": [["Casos de morbidade materna grave", casos, "int"]],
          "mmg": [["Casos de morbidade materna grave", pct(casos, obst), "pct"]],
          "mmg_grupos": [], "mmg_grupos_n": [], "mmg_criterios": [], "mmg_criterios_n": []}
    for g, rot in MMG_GRUPOS:
        n = conta("g_" + g)
        bl["mmg_grupos"].append([rot, pct(n, casos), "pct"]); bl["mmg_grupos_n"].append([rot, n, "int"])
    for ch, rot, _g in MMG_CRITERIOS:
        n = conta("c_" + ch)
        bl["mmg_criterios"].append([rot, pct(n, casos), "pct"]); bl["mmg_criterios_n"].append([rot, n, "int"])
    return bl


faltas = {}
def blocos_de(cnes):
    bl = {}
    for bloco, curto, rot, fmt in MAPA:
        vals = plan[cnes]["linhas"].get(rot)
        if vals is None:
            faltas.setdefault(rot, []).append(cnes); vals = [None] * len(ANOS)
        if plan[cnes].get("semSIH") and fmt in ("pct", "dias") and rot not in LINHAS_SINASC:
            vals = [None] * len(ANOS)          # unidade sem AIH: taxa, percentual e tempo médio do SIH não se aplicam
        bl.setdefault(bloco, []).append([curto, list(vals[:len(ANOS)]), fmt])
    bl["motivos_n"] = [[curto, vals, "int"] for curto, vals in zip(MOT_CURTO, motivos_abs(cnes))]
    bl["neo_causas_n"] = [[curto, vals, "int"] for (curto, _rot), vals in zip(NEO_LINHAS, causas_neo_abs(cnes))]
    bl.update(blocos_mmg(cnes))
    return bl

# ----------------------------------------------------------------------------- 4. maternidades
mats, avisos = [], []
for cnes in sorted(plan):
    if cnes in EXCLUIR:
        continue
    ref = nv.get(cnes)
    of = oficial.get(cnes) or oficial.get(ALIAS_OFICIAL.get(cnes, ""))
    extra = EXTRA_META.get(cnes)
    if ref:
        nome = ref["nome"].replace("—", "-"); uf = ref["uf"]; terr = dict(ref["territorio"])
        lat, lon, partos = ref.get("lat"), ref.get("lon"), ref.get("partosAIH")
    elif extra:
        nome, uf, terr = extra["nome"], extra["uf"], dict(extra["territorio"]); lat = lon = partos = None
    else:
        nome = titulo_nome((of or {}).get("nome", plan[cnes]["nome"])); uf = (of or {}).get("uf", "")
        terr = {"municipio": (of or {}).get("municipio", ""), "regiao_saude": "", "macro": "", "uf": UF_NOME.get(uf, uf)}
        lat = lon = partos = None
        avisos.append(f"{cnes} {nome}: sem território conhecido")
    tipo = of["tipo"] if of else "APOIADA"
    mats.append({
        "cnes": cnes, "nome": nome, "nomePlanilha": plan[cnes]["nome"], "uf": uf, "regiao": REGIAO_UF.get(uf, ""),
        "territorio": terr, "lat": lat, "lon": lon, "partosAIH": partos,
        "conjuntos": conjuntos_de(tipo), "tipoApoio": tipo, "oficial": of is not None,
        "origem": plan[cnes]["planilha"], "tabuladoEm": plan[cnes]["tabuladoEm"],
        "blocos": blocos_de(cnes),
    })
    if plan[cnes].get("semSIH"):
        mats[-1]["semSIH"] = True
    # 14/11/2026 (auditoria entre painéis): complexo HCFAMEMA com os dois códigos CNES, como nos outros painéis.
    # As AIH estão todas no 2025507 (conferido no SIH-RD de SP em 2019, 2022 e 2025: nenhuma AIH no 2025523);
    # a ficha de cadastro exibida é a do código da lista oficial (2025523) e as habilitações reúnem os dois.
    if cnes in ALIAS_OFICIAL:
        mats[-1]["cnesComplexo"] = sorted([cnes, ALIAS_OFICIAL[cnes]]); mats[-1]["cnesFicha"] = ALIAS_OFICIAL[cnes]
conta = {}
for m in mats:
    for c in m["conjuntos"]: conta[c] = conta.get(c, 0) + 1
print(f"[4] {len(mats)} maternidades | por grupo (com sobreposição): {conta} | fora da lista oficial: "
      f"{[m['cnes'] + ' ' + m['nome'] for m in mats if not m['oficial']]}")
for rot, lst in faltas.items():
    print(f"    ATENÇÃO linha ausente '{rot[:60]}' em {len(lst)} unidades: {lst[:5]}")
for a in avisos: print("    ATENÇÃO:", a)
print(f"[3c] motivos de internação em números absolutos: {mot_stats}")
if mot_pendentes:
    sys.exit("ERRO: motivos de internação sem número absoluto determinado (cnes, ano, total, conjuntos possíveis): "
             f"{mot_pendentes}. Rode Extracao_SIH/67_motivos_absolutos.py UF ANO para esses casos e monte de novo.")
print(f"[3d] causas das internações neonatais em números absolutos: {neo_stats}")
print(f"[3e] morbidade materna grave conforme a literatura: {len(mmg_lit)} unidades, {len(MMG_CRITERIOS)} critérios em "
      f"{len(MMG_GRUPOS)} grupos")
if neo_pendentes:
    sys.exit("ERRO: causas das internações neonatais sem número absoluto determinado (cnes, ano, total, inteiros "
             f"possíveis por grupo): {neo_pendentes}. O número não é estimado: é preciso contar nos microdados do SIH.")

# ----------------------------------------------------------------------------- 5. ficha CNES
API = "https://apidadosabertos.saude.gov.br/cnes/estabelecimentos/{}"
API_HAB = "https://cnes.datasus.gov.br/services/estabelecimentos-habilitacoes/{}"
HEADERS = {"User-Agent": "Mozilla/5.0", "Referer": "https://cnes.datasus.gov.br/"}


def busca(url):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


saida_cnes_path = os.path.join(BASE, "cnes_dados.json")
saida_cnes = json.load(open(saida_cnes_path, encoding="utf-8")) if os.path.exists(saida_cnes_path) else {}
saida_cnes.setdefault("_atualizado_em", cnes_nv.get("_atualizado_em", date.today().isoformat()))
for c in EXCLUIR:                                      # unidade retirada do painel: a ficha sai junto
    saida_cnes.pop(c, None)
buscadas = 0
for m, c in [(m, c) for m in mats for c in (m.get("cnesComplexo") or [m["cnes"]])]:
    if c in saida_cnes:
        continue
    if c in cnes_nv:
        saida_cnes[c] = cnes_nv[c]; continue
    if c in cnes_mort:
        saida_cnes[c] = cnes_mort[c]; continue
    try:
        info = busca(API.format(int(c)))
        uid = info.get("codigo_estabelecimento_saude")
        try:
            info["habilitacoes"] = busca(API_HAB.format(uid)) if uid else None
        except Exception as e2:
            info["habilitacoes"] = None; print(f"    habilitações indisponíveis para {c}: {e2}")
        saida_cnes[c] = info; buscadas += 1
        print(f"    ficha CNES buscada na API: {c} {m['nome']} ({len(info.get('habilitacoes') or [])} habilitações)")
        time.sleep(0.4)
    except Exception as e:
        print(f"    ATENÇÃO: ficha CNES indisponível para {c} {m['nome']}: {e}")
for m in mats:
    info = saida_cnes.get(m["cnes"])
    if m["lat"] is None and info and info.get("latitude_estabelecimento_decimo_grau") is not None:
        m["lat"] = round(float(info["latitude_estabelecimento_decimo_grau"]), 5)
        m["lon"] = round(float(info["longitude_estabelecimento_decimo_grau"]), 5)
with open(saida_cnes_path, "w", encoding="utf-8") as fh:
    json.dump(saida_cnes, fh, ensure_ascii=False, indent=1)
sem_coord = [m["cnes"] + " " + m["nome"] for m in mats if m["lat"] is None]
print(f"[5] cnes_dados.json: {len(saida_cnes) - 1} fichas ({buscadas} buscadas agora) | sem coordenada: {sem_coord or 'nenhuma'}")

# ----------------------------------------------------------------------------- 6. pontos de contexto
alvo = {m["cnes"] for m in mats}
contexto = [p for p in pontos_nv if p["cnes"] not in alvo]
print(f"[6] {len(contexto)} pontos de contexto (>=480 partos/ano, fora do painel)")

# ----------------------------------------------------------------------------- 6b. dicionário de indicadores (Word, versão de 14/11/2026)
DICIONARIO_DOCX = os.path.join(PROJ, "DICIONARIO_INDICADORES_AIH_versao_2026-11-14.docx")   # versão final de 10/09/2026 + morbidade materna grave conforme a literatura
dicionario = []
if os.path.exists(DICIONARIO_DOCX):
    import zipfile, html
    x = zipfile.ZipFile(DICIONARIO_DOCX).read("word/document.xml").decode("utf-8")
    secao = ""
    for tbl in re.findall(r"<w:tbl>.*?</w:tbl>", x, re.S):
        for tr in re.findall(r"<w:tr[ >].*?</w:tr>", tbl, re.S):
            cells = []
            for tc in re.findall(r"<w:tc[ >].*?</w:tc>", tr, re.S):
                paras = ["".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p)) for p in re.findall(r"<w:p[ >].*?</w:p>", tc, re.S)]
                cells.append(html.unescape("\n".join(p.strip() for p in paras if p.strip())))
            if len(cells) == 1 and cells[0]:
                secao = cells[0]
            elif len(cells) >= 3 and cells[0] and cells[0] != "INDICADOR":
                dicionario.append({"secao": secao, "ind": cells[0], "desc": cells[1], "regra": cells[2]})
    print(f"[6b] dicionário: {len(dicionario)} indicadores em {len({d['secao'] for d in dicionario})} seções")
else:
    print("    [aviso] dicionário Word não encontrado; metodologia sem fichas")

# ----------------------------------------------------------------------------- 7. saída
dados = {"anos": ANOS, "preliminares": PRELIMINARES, "parciais": PARCIAIS, "periodos": PERIODOS,
         "rotulosAno": {k: v["rotulo"] for k, v in PERIODOS.items()},
         "regras": "v3 2026-09-09; morbidade materna grave conforme Domingues et al. (2026 e 2024), 2026-11-14",
         "mmg": {"grupos": MMG_GRUPOS, "criterios": MMG_CRITERIOS, "referencias": MMG_REFERENCIAS},
         "listaOficial": "LISTA_MATERNIDADES_POR_GRUPO_21112026", "maternidades": mats}
out = os.path.join(BASE, "dados_internacao.js")
with open(out, "w", encoding="utf-8") as fh:
    fh.write("/* Gerado por build_dados.py — não editar à mão */\n")
    fh.write("const DADOS = "); json.dump(dados, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\nconst PONTOS = "); json.dump(contexto, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\nconst DICIONARIO = "); json.dump(dicionario, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\n")
print(f"[7] gravado {out} ({os.path.getsize(out) // 1024} KB)")
