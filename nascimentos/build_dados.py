# -*- coding: utf-8 -*-
"""
Consolida os dados do novo Painel NV2026:
  1. DADOS  - 59 maternidades estratégicas (blocos SINASC) extraídos do painel antigo
              + coordenadas lat/lon dos CSVs GEO (Volume de partos Maio26)
  2. GEO    - polígonos compactados (uf / macro / rs) da página de referência (somente leitura)
  3. PONTOS - todos os estabelecimentos com partos (contexto no mapa), com CNES, nome,
              lat/lon, UF, macrorregião e volume anual de partos

Saída: dados_nv2026.js (const GEO / DADOS / PONTOS prontos para embutir no HTML)
"""
import re, json, csv, glob, os, sys, unicodedata

BASE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(BASE)
DOCS = os.path.dirname(PROJ)

PAINEL_ANTIGO = os.path.join(PROJ, "Apresentacoes_2026_NovoTemplate", "Painel_NV2026.html")
REF_PAGE      = os.path.join(DOCS, "Indicadores Partos", "index.html")   # leitura apenas
CSV_GEO_DIR   = os.path.join(DOCS, "Volume de partos Maio26", "Planilhas com GEO")

def norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    return "".join(c for c in s if unicodedata.category(c) != "Mn").upper().strip()

# ---------- 1. DADOS do painel antigo ----------
html = open(PAINEL_ANTIGO, encoding="utf-8").read()
m = re.search(r'const DADOS =\n(\{.*?\})\n;', html, re.S)
dados = json.loads(m.group(1))
mats = dados["maternidades"]
for mt in mats:                      # nomes sem travessão (padrão tipográfico do painel)
    mt["nome"] = mt["nome"].replace("—", "-")
    mt["nome"] = mt["nome"].replace("(Ebserh)", "(HU Brasil)")   # nome adotado pela rede em 03/2026 (pedido de 14/11/2026)
print(f"[1] {len(mats)} maternidades extraídas do painel antigo")

# ---------- 2. pontos com coordenadas ----------
pontos = {}
for f in glob.glob(os.path.join(CSV_GEO_DIR, "*_GEO.csv")):
    uf = re.search(r'[_\s-]([A-Z]{2})_GEO\.csv$', os.path.basename(f)).group(1)
    with open(f, encoding="utf-8-sig") as fh:
        for row in csv.DictReader(fh):
            c = str(row.get("CNES", "")).strip()
            lat, lon = row.get("LATITUDE"), row.get("LONGITUDE")
            if not (c and lat and lon):
                continue
            try:
                total = float(row.get("TOTAL") or 0)
            except ValueError:
                total = 0
            pontos[c] = {
                "cnes": c,
                "nome": (row.get("NOME_LIMPO") or "").title(),
                "uf": uf,
                "mun": (row.get("MUNICÍPIO") or row.get("MUNICIPIO_API") or "").title(),
                "macro": row.get("MACRO") or "",
                "lat": round(float(lat), 5),
                "lon": round(float(lon), 5),
                "partos": int(total),
            }
print(f"[2] {len(pontos)} estabelecimentos com coordenadas")

# coordenadas corrigidas (17/11/2026): a auditoria pela malha municipal do IBGE (auditar_coordenadas.py, no repositório
# do site) lista os estabelecimentos cuja coordenada do cadastro cai fora do próprio município; para eles vale a sede
# do município. Os painéis de Internação, Mortalidade e Habilitações herdam estas coordenadas.
for _cand in (os.path.join(BASE, "..", "coordenadas_corrigidas.json"),
              os.path.join(os.path.dirname(os.path.dirname(BASE)), "Página principal", "coordenadas_corrigidas.json")):
    if os.path.exists(_cand):
        _corr = json.load(open(_cand, encoding="utf-8"))["correcoes"]
        _n = 0
        for _c, _v in _corr.items():
            if _c in pontos:
                pontos[_c]["lat"], pontos[_c]["lon"] = _v["lat"], _v["lon"]; _n += 1
        print(f"[2b] {_n} coordenadas corrigidas para a sede do município (de {len(_corr)} na lista)")
        break
else:
    print("   ATENÇÃO: coordenadas_corrigidas.json não encontrado; mantidas as coordenadas do cadastro")

# coordenadas nas maternidades estratégicas
sem = []
for mt in mats:
    p = pontos.get(mt["cnes"])
    if p:
        mt["lat"], mt["lon"] = p["lat"], p["lon"]
        mt["partosAIH"] = p["partos"]
    else:
        sem.append(mt["nome"])
if sem:
    print("   ATENÇÃO — sem coordenada:", sem)
else:
    print("   todas as maternidades estratégicas têm lat/lon")

# ---------- 2b. unidades novas: EBSERH e QUALINEO ----------
# As 59 do painel antigo sao o conjunto "estrategica". A partir de 08/2026 entram
# tambem as unidades da planilha EBSERH e as novas do QUALINEO 26/27 - cada unidade
# guarda em `conjuntos` a que grupos pertence (uma unidade pode estar em mais de um).
import importlib.util
import blocos_painel

ANOS_TXT = [str(a) for a in dados.get("anos", range(2019, 2026))]
ADICIONAIS = [
    ("ebserh",   "INDICADORES MATERNIDADES DE REFERENCIA_EBSERH_2019_2025.xlsx", "_config_ebserh"),
    ("qualineo", "INDICADORES MATERNIDADES QUALINEO NOVAS_2019_2025.xlsx", "_config_qualineo"),
    ("qualineo", "INDICADORES MATERNIDADES DE REFERENCIA_2019_2025 atualizada 22_7.xlsx",
     "_config_qualineo2"),
    ("qualineo", "INDICADORES MATERNIDADES QUALINEO NOVE_2019_2025.xlsx", "_config_qualineo_nove"),
    # Iauarete veio na planilha APOIADAS de indicadores assistenciais (28/08/2026);
    # entra no conjunto das estrategicas/apoiadas para a coordenacao avaliar
    ("estrategica", "INDICADORES MATERNIDADE IAUARETE_2019_2025.xlsx", "_config_iauarete"),
    # 23/09/2026: Carmosina Coutinho/MA, Santa Casa de Sobral/CE e Santa Casa de Franca/SP,
    # pedidas pela coordenacao (Brenda) para decks + painel; nao constam da lista oficial
    # por grupo de 09/09, por isso entram como o Iauarete (estrategicas/apoiadas)
    ("estrategica", "INDICADORES MATERNIDADES ADICIONAIS MA CE SP_2019_2025.xlsx",
     "_config_adicionais_ma_ce_sp"),
    # 13/11/2026: igualacao das unidades entre os paineis (pedido da coordenacao). CISAM e Hospital da Mulher do
    # Recife constam da lista oficial de 09/09 (QUALINEO) e ja estavam nos paineis de Internacao e de Mortalidade;
    # a planilha de indicadores e os perfis foram gerados em 12/09 (lote ADICIONAIS PE), mas nao tinham entrado aqui
    ("qualineo", "INDICADORES MATERNIDADES ADICIONAIS PE_2019_2025.xlsx", "_config_adicionais_pe"),
    # 21/11/2026: Hospital de Clínicas de Porto Alegre (2237601) e Hospital Materno Infantil Dr Joaquim Sampaio (2415844,
    # Ilhéus/BA), do grupo QUALINEO 3, incluídos na lista de maternidades por grupo de 21/11/2026 (coordenação)
    ("qualineo", "INDICADORES MATERNIDADES ADICIONAIS RS BA_2019_2025.xlsx", "_config_adicionais_rs_ba"),
]
# nome de exibicao igual ao ja publicado nos paineis de Internacao e de Mortalidade
NOME_NO_PAINEL = {"2711613": "CISAM - Centro Integrado de Saúde Amaury de Medeiros"}

# coordenadas de unidades fora do acervo AIH (sem producao de parto na AIH):
# Iauarete = ficha CNES (API apidadosabertos, 28/08/2026)
COORDS_EXTRA = {"2717387": {"lat": -0.1364627, "lon": -67.083642, "partos": None}}
CFG_DIR = os.path.join(PROJ, "Gerador_NV2026", "adicionar_unidades")
UF_NOME_PT = {"RO":"Rondônia","AC":"Acre","AM":"Amazonas","RR":"Roraima","PA":"Pará","AP":"Amapá",
              "TO":"Tocantins","MA":"Maranhão","PI":"Piauí","CE":"Ceará","RN":"Rio Grande do Norte",
              "PB":"Paraíba","PE":"Pernambuco","AL":"Alagoas","SE":"Sergipe","BA":"Bahia",
              "MG":"Minas Gerais","ES":"Espírito Santo","RJ":"Rio de Janeiro","SP":"São Paulo",
              "PR":"Paraná","SC":"Santa Catarina","RS":"Rio Grande do Sul","MS":"Mato Grosso do Sul",
              "MT":"Mato Grosso","GO":"Goiás","DF":"Distrito Federal"}

def _carrega_config(nome):
    spec = importlib.util.spec_from_file_location(nome, os.path.join(CFG_DIR, nome + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

por_cnes = {m["cnes"].zfill(7): m for m in mats}
for m in mats:
    m["conjuntos"] = ["estrategica"]

novas = 0
for conjunto, xlsx, cfg_nome in ADICIONAIS:
    cfg = _carrega_config(cfg_nome)
    alvo = {c.zfill(7) for c in cfg.CNES}
    blocos = blocos_painel.blocos_da_planilha(os.path.join(PROJ, xlsx), ANOS_TXT, alvo)
    for cnes in sorted(alvo):
        if cnes not in blocos:
            print(f"   ATENÇÃO: {cnes} sem bloco em {xlsx}"); continue
        nome_pl, aba, bl, terr = blocos[cnes]
        ja = por_cnes.get(cnes)
        if ja is not None:                       # ja e uma das 59: so marca o conjunto
            if conjunto not in ja["conjuntos"]: ja["conjuntos"].append(conjunto)
            continue
        uf = cfg.UF_POR_CNES[cnes]
        mt = {"cnes": cnes, "nome": NOME_NO_PAINEL.get(cnes, cfg.NOME_EXIBICAO[cnes]), "nomePlanilha": nome_pl,
              "uf": uf, "regiao": aba,
              "territorio": {"municipio": terr.get("municipio", ""),
                             "regiao_saude": terr.get("regiao_saude", ""),
                             "macro": terr.get("macro", ""),
                             "uf": terr.get("uf", UF_NOME_PT.get(uf, uf))},
              "blocos": bl, "conjuntos": [conjunto]}
        p = pontos.get(cnes) or COORDS_EXTRA.get(cnes)
        if p:
            mt["lat"], mt["lon"], mt["partosAIH"] = p["lat"], p["lon"], p["partos"]
        else:
            mt["lat"] = mt["lon"] = None; mt["partosAIH"] = None
            print(f"   ATENÇÃO: {cnes} {mt['nome']} sem lat/lon")
        mats.append(mt); por_cnes[cnes] = mt; novas += 1

conta = {}
for m in mats:
    for c in m["conjuntos"]: conta[c] = conta.get(c, 0) + 1
print(f"[2b] {novas} unidades novas | total {len(mats)} | por conjunto: {conta}")

# 21/11/2026 (coordenação): saem dos painéis a Unidade Hospitalar de Iauareté (2717387/AM) e o Hospital Dr. Claudionor
# Couto Roriz (2495279/RO), que não constam da lista de maternidades por grupo de 21/11/2026.
# 22/12/2026 (coordenação): saem também o Hospital Geral de Bonsucesso (2269880/RJ), o Hospital Municipal Desembargador
# Leal Junior (2268922/RJ) e o Hospital Regional Adamastor Teixeira de Oliveira (2798484/RO).
EXCLUIR = {"2717387", "2495279", "2269880", "2268922", "2798484"}
antes_exc = len(mats)
mats[:] = [m for m in mats if m["cnes"].zfill(7) not in EXCLUIR]      # mats é a própria lista de dados["maternidades"]
print(f"[2b2] unidades retiradas por decisão da coordenação: {antes_exc - len(mats)} | total {len(mats)}")

# ---------- 2c. indicadores assistenciais (planilhas de 26/08/2026) ----------
# Perfil sociodemografico (SINASC), internacoes obstetricas/neonatais (SIH) e
# morbidade neonatal — ver Indicadores_Assistenciais/LEIA-ME.md.
import blocos_assistenciais

assist_xlsx, avisos_a = blocos_assistenciais.carregar(os.path.join(PROJ, "Indicadores_Assistenciais"))
# 29/09/2026: as planilhas xlsx de 31/08 (v1) servem so de MOLDE; os valores vem do JSON v3
# (regras aprovadas em 09/09, as mesmas dos decks). PERFIL_SO: o Painel NV guarda apenas as secoes
# de perfil da mae (SINASC); as de internacao foram para o Painel de Internacao (Projeto Apresentacoes Internacao).
import blocos_adicionais
assist, avisos_v3 = blocos_adicionais.carregar_v3(assist_xlsx["0000434"])
avisos_a += avisos_v3
print(f"[2c] blocos assistenciais do JSON v3: {len(assist)} (molde: {len(assist_xlsx)} blocos xlsx de 31/08)")
PERFIL_SO = ("PERFIL SÓCIO-DEMOGRÁFICO (SINASC)", "PERFIL OBSTÉTRICO (SINASC)")
# 23/09/2026: unidades adicionais fora das planilhas da coordenacao - blocos montados dos
# JSON das extracoes proprias, com a estrutura de um bloco oficial como molde
extra, avisos_x = blocos_adicionais.carregar(assist_xlsx["0000434"])
for cnes, b in extra.items():
    if cnes in assist:
        avisos_x.append(f"{cnes} ja tinha bloco oficial - mantido o oficial"); continue
    assist[cnes] = b
avisos_a += avisos_x
print(f"[2c] blocos assistenciais adicionais (JSON): {len(extra)}")
com_a = 0
for m in mats:
    b = assist.pop(m["cnes"], None)
    if b:
        m["assistenciais"] = {"origem": b["origem"], "secoes": [s for s in b["secoes"] if s["titulo"] in PERFIL_SO]}
        com_a += 1
sem_a = [m for m in mats if "assistenciais" not in m]
print(f"[2c] indicadores assistenciais: {com_a} unidades com bloco | {len(sem_a)} sem")
for m in sem_a:
    print(f"     sem bloco: {m['cnes']} {m['nome']}")
for cnes, b in assist.items():
    print(f"     ATENÇÃO bloco sem unidade no painel: {cnes} {b['nome']} ({b['origem']})")
for a in avisos_a:
    print("     AVISO:", a)

# ---------- 2c2. correções da auditoria entre painéis (14/11/2026) ----------
# Grupos pela lista oficial de 09/09/2026, linhas de território pelos microdados (regionalização vigente), complexo
# HCFAMEMA com os dois códigos CNES e coluna Total refeita. Ver ajustes_auditoria.py; as alterações ficam em
# ajustes_auditoria_2026-11-14.csv.
import ajustes_auditoria
alt_aud, resumo_aud = ajustes_auditoria.aplicar(mats)
print(f"[2c2] auditoria entre painéis: {len(alt_aud)} células alteradas | {resumo_aud}")
conta = {}
for m in mats:
    for c in m["conjuntos"]: conta[c] = conta.get(c, 0) + 1
print(f"      grupos pela lista oficial: {conta}")

# ---------- 2d. 1º semestre de 2026 (18/10/2026): coluna extraída direto do microdado ----------
# Extracao_SINASC: py 1_coleta_unidades.py 2026S1 -> py 2_tabelas_unidades.py 2026S1 ->
# py 10_perfil_sociodemografico.py --periodo 2026S1 -> py 11_perfil_obstetrico_novos.py --periodo 2026S1.
# A coluna entra antes do Total de cada bloco (e ao fim das linhas de perfil); o Total continua sendo o
# acumulado 2019-2025. Validação do conversor: py coluna_periodo.py 2025 (reproduz a coluna 2025 em 99,9%).
import coluna_periodo
PERIODOS = [("2026S1", 2026, "1º sem. 2026", list(range(1, 7)), "janeiro a junho de 2026",
             "SINASC 2026 preliminar (OpenDataSUS, arquivo de 02/10/2026)", "2026-10-18")]
for per, ano_p, rot_p, meses_p, desc_p, fonte_p, data_p in PERIODOS:
    av_p, sem_p = coluna_periodo.acrescentar(dados, per, ano_p, rot_p, meses_p, desc_p, fonte_p, data_p)
    print(f"[2d] coluna {rot_p} ({per}) acrescentada em {len(mats)} unidades | anos: {dados['anos']} | sem registros no período: {sem_p or 'nenhuma'}")
    for a in av_p: print("     AVISO:", a)
    alt_p = ajustes_auditoria.territorio_do_periodo(mats, per, len(dados["anos"]) - 1, {s.split()[0] for s in sem_p})
    alt_aud += alt_p
    if alt_p: print(f"     território preenchido nas unidades sem registro no período: {len(alt_p)} células")
import csv as _csv
with open(os.path.join(BASE, "ajustes_auditoria_2026-11-14.csv"), "w", encoding="utf-8-sig", newline="") as fh:
    w = _csv.writer(fh, delimiter=";"); w.writerow(["cnes", "unidade", "bloco", "linha", "coluna", "antes", "depois", "motivo"]); w.writerows(alt_aud)

# ---------- 2e. rótulos das faixas de consultas de pré-natal (14/11/2026) ----------
# A planilha de uma unidade (Maternidade Escola da UFRJ) traz as faixas de consultas com outra redação ("de 1 a 3",
# "de 4 a 6", "7 e mais"). Os números são os mesmos, mas o indicador "7 ou mais consultas" procura a linha pelo
# rótulo padrão e ficava sem valor para a unidade. Aqui os rótulos são igualados aos das demais.
ROTULOS_PRENATAL = {"de 1 a 3": "1-3 consultas", "de 4 a 6": "4-6 consultas", "7 e mais": "7 e + consultas"}
PRENATAL_PADRAO = ["Nenhuma", "1-3 consultas", "4-6 consultas", "7 e + consultas", "Ignorado", "Total"]
igualados = []
for mt in mats:
    bl = mt.get("blocos", {}).get("prenatal")
    if not bl:
        continue
    for linha_pn in bl:
        if linha_pn[0] in ROTULOS_PRENATAL:
            linha_pn[0] = ROTULOS_PRENATAL[linha_pn[0]]
            if mt["cnes"] not in igualados: igualados.append(mt["cnes"])
    if [l[0] for l in bl] != PRENATAL_PADRAO:
        sys.exit(f"ERRO: faixas de consultas de pré-natal fora do padrão em {mt['cnes']} {mt['nome']}: {[l[0] for l in bl]}")
print(f"[2e] rótulos de consultas de pré-natal igualados em: {igualados or 'nenhuma unidade'}")

# ---------- 2f. números absolutos do Perfil das mães (22/11/2026) ----------
# As tabelas do Perfil das mães e do pré-natal adequado mostravam só o percentual. Cada linha ganha o campo "n", da
# contagem no SINASC (Extracao_SINASC: py 13_perfil_contagens.py); os percentuais não mudam. Ver perfil_contagens.py.
import perfil_contagens
resumo_pc, avisos_pc = perfil_contagens.acrescentar(dados, {ano_p: per for per, ano_p, *_ in PERIODOS})
print(f"[2f] números absolutos do Perfil das mães: {resumo_pc}")
for a in avisos_pc: print("     AVISO:", a)

# ---------- 3. GEO compactado da referência ----------
ref = open(REF_PAGE, encoding="utf-8").read()
m = re.search(r'const GEO = (\{.*?\});', ref, re.S)
geo = json.loads(m.group(1))
print(f"[3] GEO: {', '.join(f'{k}={len(v)}' for k, v in geo['niveis'].items())}")

# ---------- 4. PONTOS de contexto (>=480 partos/ano, critério da apresentação) ----------
estrategicos = {mt["cnes"] for mt in mats}
contexto = [p for p in pontos.values()
            if p["partos"] >= 480 and p["cnes"] not in estrategicos]
contexto.sort(key=lambda p: -p["partos"])
print(f"[4] {len(contexto)} pontos de contexto (>=480 partos, não estratégicos)")

# ---------- 5. saída ----------
out = os.path.join(BASE, "dados_nv2026.js")
with open(out, "w", encoding="utf-8") as fh:
    fh.write("/* Gerado por build_dados.py — não editar à mão */\n")
    fh.write("const GEO = ")
    json.dump(geo, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\nconst DADOS = ")
    json.dump(dados, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\nconst PONTOS = ")
    json.dump(contexto, fh, ensure_ascii=False, separators=(",", ":"))
    fh.write(";\n")
print(f"[5] gravado {out} ({os.path.getsize(out)//1024} KB)")
