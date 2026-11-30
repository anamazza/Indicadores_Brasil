# -*- coding: utf-8 -*-
"""Gera as réplicas do site por grupo (pedido da coordenação em 26/11/2026).

O painel completo (120 maternidades) continua como está. Este script produz, a partir dele, dois sites iguais ao
completo, cada um só com as maternidades de um grupo:

    hu-brasil/     Atenção Obstétrica, Neonatal e Gestão das Maternidades HU Brasil
    qualineo-3/    Atenção Obstétrica, Neonatal e Gestão das Maternidades QUALINEO 3

Cada réplica tem a página principal e os quatro painéis (nascimentos, internacao, mortalidade, habilitacoes).

Regras
- Os dados das unidades dos outros grupos NÃO vão para os arquivos da réplica (não basta esconder na tela): o JSON
  embutido em cada painel é filtrado aqui. Uma unidade que pertence a mais de um grupo entra na réplica de cada grupo
  a que pertence, marcada só com o grupo da réplica.
- Os painéis rodam no modo de um grupo só (constante GRUPO_PAINEL, lida pelo painel_app.js de cada painel), que
  esconde legendas, seletores e botões dos outros grupos; as médias do comparador são só do grupo.
- Perfil e Estrutura: as unidades dos outros grupos entram entre as demais unidades do CNES, sem marca de grupo
  (habilitacoes/build_dados.py, consolidar(grupo=...)).
- No mapa de unidades, os pontos de contexto (demais estabelecimentos) continuam sem as 120 unidades do painel
  completo, de modo que as unidades dos outros grupos não aparecem nem como contexto.
- Os endereços entre as páginas viram relativos, para a réplica funcionar em qualquer pasta ou repositório.
- A réplica não é aplicativo instalável nem traz a apostila.

Uso (na raiz do repositório, depois de montar os quatro painéis e a página principal):
    py -3.12 gerar_paineis_por_grupo.py [pasta_de_saida]
Saída padrão: as pastas hu-brasil/ e qualineo-3/ do próprio repositório, publicadas junto com o site (a página
principal do painel completo tem um botão para cada uma). O script confere o resultado e para se achar, em uma
réplica, alguma unidade de outro grupo. Cada réplica leva um replica.json com a impressão digital das páginas de
origem; o verificar_site.py reprova a publicação se o painel completo mudar e as réplicas não forem geradas de novo."""
import base64, hashlib, io, json, os, re, shutil, sys
from datetime import date

sys.stdout.reconfigure(encoding="utf-8")
REPO = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else REPO
BASE_URL = "https://anamazza.github.io/Indicadores_Brasil/"
PROJETO = "Qualificação do Modelo de Gestão em Maternidades Estratégicas na Rede de Atenção à Saúde Materna e Neonatal"

# "site": endereço próprio de cada réplica, que é o que se envia ao grupo (30/11/2026). É um repositório à parte, que
# copia a pasta da réplica deste repositório (fluxo "Atualizar painel" de lá, uma vez por dia ou sob comando).
GRUPOS = {
    "ebserh":   {"pasta": "hu-brasil",  "nome": "HU Brasil",  "logo": "hu_brasil.png",
                 "site": "https://anamazza.github.io/Indicadores_HU_Brasil/", "repo": "anamazza/Indicadores_HU_Brasil",
                 "titulo": "Atenção Obstétrica, Neonatal e Gestão das Maternidades HU Brasil"},
    "qualineo": {"pasta": "qualineo-3", "nome": "QUALINEO 3", "logo": "qualineo.png",
                 "site": "https://anamazza.github.io/Indicadores_QUALINEO_3/", "repo": "anamazza/Indicadores_QUALINEO_3",
                 "titulo": "Atenção Obstétrica, Neonatal e Gestão das Maternidades QUALINEO 3"},
}
PAINEIS = ["nascimentos", "internacao", "mortalidade"]

CSS_LOGO = """
<style>
/* réplica por grupo: logomarca do grupo ao lado do título */
.titulo-com-logo{display:flex; align-items:center; gap:1rem; margin-top:.6rem}
.titulo-com-logo h1{margin:0 !important}
.logo-grupo{width:78px; height:78px; flex:0 0 auto; border-radius:14px; object-fit:cover; box-shadow:0 2px 10px rgba(0,0,0,.28)}
@media (max-width:640px){ .titulo-com-logo{gap:.7rem} .logo-grupo{width:54px; height:54px; border-radius:10px} }
</style>
"""


def nome_na_replica(nome, grupo):
    """O nome de uma unidade traz a marca de outro grupo: Maternidade Escola Assis Chateaubriand (HU Brasil). Fora da
    réplica do HU Brasil a marca sai do nome."""
    return nome if grupo == "ebserh" else nome.replace(" (HU Brasil)", "")


def le(caminho):
    return io.open(caminho, encoding="utf-8", newline="").read()


def grava(caminho, texto):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    io.open(caminho, "w", encoding="utf-8", newline="").write(texto)


def troca(html, antigo, novo, onde, minimo=1, maximo=None):
    """Troca obrigatória: para se o trecho não estiver na página, para a réplica não sair com texto do painel completo."""
    n = html.count(antigo)
    if n < minimo or (maximo is not None and n > maximo):
        raise SystemExit(f"ERRO ({onde}): esperava {minimo}{'' if maximo is None else ' a ' + str(maximo)} ocorrência(s), achei {n}: {antigo[:90]!r}")
    return html.replace(antigo, novo)


def dados_embutidos(html, onde):
    """Devolve (DADOS, início, fim) do JSON de 'const DADOS = {...}' embutido na página."""
    marca = "const DADOS = "
    if html.count(marca) != 1:
        raise SystemExit(f"ERRO ({onde}): esperava um 'const DADOS = ', achei {html.count(marca)}")
    i = html.index(marca) + len(marca)
    dados, fim = json.JSONDecoder().raw_decode(html, i)
    return dados, i, fim


def poe_dados(html, dados, i, fim, grupo):
    marca = "const DADOS = "
    antes = html[:i - len(marca)]
    return (antes + f'const GRUPO_PAINEL = "{grupo}";   /* réplica de um só grupo: ver gerar_paineis_por_grupo.py */\n'
            + marca + json.dumps(dados, ensure_ascii=False, separators=(",", ":")) + html[fim:])


def logo_html(g):
    arq = os.path.join(REPO, "logos_grupos", g["logo"])
    b64 = base64.b64encode(open(arq, "rb").read()).decode("ascii")
    return f'<img class="logo-grupo" src="data:image/png;base64,{b64}" alt="{g["nome"]}"/>'


def titulo_com_logo(html, h1_antigo, h1_novo, g, onde):
    html = troca(html, h1_antigo, f'<div class="titulo-com-logo">{logo_html(g)}{h1_novo}</div>', onde, 1, 1)
    return troca(html, "</head>", CSS_LOGO + "</head>", onde, 1, 1)


def tira_outros_grupos(html, grupo, onde, atributo="data-grupo"):
    """Tira da marcação da página o que é dos outros grupos (legenda do mapa, rótulo dos seletores e botões do
    comparador). O app já esconde esses elementos no modo de um grupo; aqui os nomes saem também do arquivo."""
    for x in ("apoiada", "ebserh", "qualineo"):
        if x == grupo:
            continue
        # itens de legenda e marcas do cabeçalho: saem inteiros
        html, n1 = re.subn(r'\s*<span(?: class="item")? ' + atributo + '="' + x + r'"><(?:span|i) class="bolinha [^"]*"></(?:span|i)>[^<]*</span>', "", html)
        # seletor de unidades do grupo: o bloco fica (o app procura o seletor), sem o nome e escondido
        html, n2 = re.subn(r'<div class="dossie-conj" ' + atributo + '="' + x + r'">(\s*<p class="rot-conj"><span class="bolinha [^"]*"></span>)[^<]*(<b id=)',
                           r'<div class="dossie-conj" ' + atributo + '="' + x + r'" style="display:none">\1\2', html)
        # botões do comparador
        html, n3 = re.subn(r'\s*<button data-grupo="' + x + r'"(?: class="ativo")?>[^<]*</button>', "", html)
        if n1 < 1 or n2 != 1:
            raise SystemExit(f"ERRO ({onde}): marcação do grupo {x} não encontrada (legenda {n1}, seletor {n2})")
    html = html.replace(f'<button data-grupo="{grupo}">', f'<button data-grupo="{grupo}" class="ativo">')
    return html


def comuns(html, g, onde, base_rel):
    """Trocas que valem para todas as páginas da réplica."""
    html = html.replace(BASE_URL, base_rel)
    # a réplica não registra o service worker do painel completo nem aponta para o repositório dele
    html = re.sub(r'navigator\.serviceWorker\.register\("/Indicadores_Brasil/sw\.js"\)\.catch\(function\(\)\{\}\);', "", html)
    html = re.sub(r'\s*<a href="https://github\.com/anamazza/Indicadores_Brasil">[^<]*</a>\.?', "", html)
    if "Indicadores_Brasil" in html:
        raise SystemExit(f"ERRO ({onde}): sobrou referência ao painel completo")
    html = html.replace(PROJETO, g["titulo"])                       # rodapé: o nome do projeto cita outro grupo
    return html


def painel_indicadores(p, grupo, g, completos):
    onde = f"{g['pasta']}/{p}"
    html = le(os.path.join(REPO, p, "index.html"))
    dados, i, fim = dados_embutidos(html, onde)
    todas = dados["maternidades"]
    completos[p] = todas
    fica = [m for m in todas if grupo in (m.get("conjuntos") or [])]
    codigos = {m["cnes"] for m in fica}
    for m in fica:
        m["conjuntos"] = [grupo]
        m.pop("tipoApoio", None)
        m["nome"] = nome_na_replica(m["nome"], grupo)
    dados["maternidades"] = fica
    for per in (dados.get("periodos") or {}).values():             # unidades sem dados no período: só as do grupo
        if isinstance(per, dict) and "unidadesSemDados" in per:
            per["unidadesSemDados"] = [u for u in per["unidadesSemDados"] if u.split()[0] in codigos]
    if p == "nascimentos":
        # total de nascidos vivos do Brasil (soma das 27 UFs): no painel completo o app soma a UF de cada unidade;
        # na réplica o grupo pode não ter unidade em todas as UFs, então o total vai pronto
        por_uf = {}
        for m in todas:
            por_uf[m["uf"]] = m["blocos"]["nv_territorio"][4][1]
        if len(por_uf) != 27:
            raise SystemExit(f"ERRO ({onde}): o painel completo deveria ter unidades nas 27 UFs, achei {len(por_uf)}")
        series = list(por_uf.values())
        dados["nvBrasil"] = [sum((s[k] or 0) for s in series) for k in range(len(series[0]))]
    html = poe_dados(html, dados, i, fim, grupo)
    html = comuns(html, g, onde, "../")
    # títulos da página
    html = troca(html, "Maternidades Apoiadas pelo IFF</title>", f"Maternidades {g['nome']}</title>", onde, 1, 1)
    m = re.search(r'<h1 style="margin-top:\.6rem">([^<]*)Maternidades Apoiadas pelo IFF</h1>', html)
    if not m:
        raise SystemExit(f"ERRO ({onde}): título da página não encontrado")
    html = titulo_com_logo(html, m.group(0), f'<h1 style="margin-top:.6rem">{m.group(1)}Maternidades {g["nome"]}</h1>', g, onde)
    # textos que listam os três grupos
    html = troca(html, "escolha primeiro o grupo (Estratégicas, HU Brasil ou QUALINEO 3) e compare", "compare", onde, 1, 1)
    html = tira_outros_grupos(html, grupo, onde)
    grava(os.path.join(SAIDA, g["pasta"], p, "index.html"), html)
    return fica


def painel_estrutura(grupo, g):
    onde = f"{g['pasta']}/habilitacoes"
    sys.path.insert(0, os.path.join(REPO, "habilitacoes"))
    import build_dados
    novos = build_dados.consolidar(grupo=grupo)
    for m in novos["maternidades"]:
        m["nome"] = nome_na_replica(m["nome"], grupo)
    html = le(os.path.join(REPO, "habilitacoes", "index.html"))
    _, i, fim = dados_embutidos(html, onde)
    html = poe_dados(html, novos, i, fim, grupo)
    html = comuns(html, g, onde, "../")
    h1 = '<h1 style="margin-top:.6rem">Perfil e Estrutura das Maternidades</h1>'
    html = titulo_com_logo(html, h1, h1, g, onde)
    html = troca(html, "com a identificação das unidades apoiadas nos três grupos", f"com a identificação das unidades do grupo {g['nome']}", onde, 1, 1)
    html = troca(html, "as apoiadas ou um dos três grupos)", f"ou só as do grupo {g['nome']})", onde, 1, 1)
    html = troca(html, "das maternidades apoiadas (grupos Estratégicas, HU Brasil e QUALINEO 3)", f"das maternidades do grupo {g['nome']}", onde, 1, 1)
    html = tira_outros_grupos(html, grupo, onde, "data-grupo-fixo")
    # nota (seção desabilitada) que lista os três grupos
    html = troca(html, "como nos painéis de Internação e de Mortalidade: Estratégicas, HU Brasil e QUALINEO 3.", "como nos painéis de Internação e de Mortalidade.", onde, 1, 1)
    grava(os.path.join(SAIDA, g["pasta"], "habilitacoes", "index.html"), html)
    return novos


def pagina_principal(g):
    onde = f"{g['pasta']}/index"
    html = le(os.path.join(REPO, "index.html"))
    # os botões das réplicas existem só na página principal do painel completo
    html, n0 = re.subn(r"\s*<!-- POR-GRUPO:INICIO.*?<!-- POR-GRUPO:FIM -->", "", html, flags=re.S)
    if n0 != 1:
        raise SystemExit(f"ERRO ({onde}): bloco dos painéis por grupo não encontrado na página principal")
    html = comuns(html, g, onde, "")
    html = troca(html, "<title>Painéis de Indicadores · Maternidades Estratégicas · IFF/Fiocruz</title>", f"<title>{g['titulo']}</title>", onde, 1, 1)
    html = troca(html, "Painéis de Indicadores · Maternidades Estratégicas · 2019", f"Painéis de Indicadores · Maternidades {g['nome']} · 2019", onde, 1, 1)
    h1 = "<h1>Atenção Obstétrica e Neonatal e de Gestão das Maternidades Apoiadas pelo IFF</h1>"
    html = titulo_com_logo(html, h1, f"<h1>{g['titulo']}</h1>", g, onde)
    html = troca(html, "indicadores das maternidades dos grupos Estratégicas, HU Brasil e QUALINEO 3", f"indicadores das maternidades do grupo {g['nome']}", onde, 1, 1)
    # 30/11/2026 (Ana): nas páginas dos grupos o texto não cita a metodologia, que está desabilitada nos painéis desde
    # 23/11. Na página principal do painel geral o texto fica como está (pedido: só nos dois endereços dos grupos).
    html = troca(html, "com perfil por unidade, mapas, comparadores e metodologia, e as habilitações",
                 "com perfil por unidade, mapas e comparadores, e as habilitações", onde, 1, 1)
    html = troca(html, "2026, comparador entre unidades e entre anos, e metodologia com a fonte oficial e o cálculo de cada indicador.",
                 "2026, e comparador entre unidades e entre anos.", onde, 1, 1)
    if re.search(r"[Mm]etodolog", re.sub(r"<(script|style)\b.*?</\1>", " ", html, flags=re.S)):
        raise SystemExit(f"ERRO ({onde}): sobrou menção à metodologia no texto da página")
    # 30/11/2026 (coordenação): cada réplica é enviada só ao seu grupo, em endereço próprio (GRUPOS[...]["site"]), e
    # não pode levar ao painel geral. Saiu o botão "Voltar ao painel geral", que tinha entrado em 29/11.
    # a réplica não é aplicativo instalável: sem manifesto e sem service worker (o do painel completo tem outro escopo)
    html, n1 = re.subn(r'<link rel="manifest"[^>]*>\s*', "", html)
    html, n2 = re.subn(r'navigator\.serviceWorker\.register\("sw\.js"\)\.catch\(function\(\)\{\}\);', "", html)
    if n1 != 1 or n2 != 1:
        raise SystemExit(f"ERRO ({onde}): manifesto ou service worker não encontrados ({n1}, {n2})")
    grava(os.path.join(SAIDA, g["pasta"], "index.html"), html)
    dst = os.path.join(SAIDA, g["pasta"], "icons")
    os.makedirs(dst, exist_ok=True)
    for f in ("maos-192.png", "maos-180.png"):
        shutil.copy2(os.path.join(REPO, "icons", f), os.path.join(dst, f))


ORIGENS = ["index.html", "nascimentos/index.html", "internacao/index.html", "mortalidade/index.html",
           "habilitacoes/index.html", "habilitacoes/universo_cnes.json", "gerar_paineis_por_grupo.py"]


def impressoes():
    """Impressão digital dos arquivos de que as réplicas dependem (sem diferença de fim de linha)."""
    out = {}
    for rel in ORIGENS:
        dados = open(os.path.join(REPO, *rel.split("/")), "rb").read().replace(b"\r\n", b"\n")
        out[rel] = hashlib.sha1(dados).hexdigest()
    return out


def confere(grupo, g, completos, por_painel, estrutura):
    """Para se a réplica trouxer alguma unidade de fora do grupo."""
    problemas = []
    for p in PAINEIS:
        html = le(os.path.join(SAIDA, g["pasta"], p, "index.html"))
        dados, _, _ = dados_embutidos(html, p)
        dentro = {m["cnes"] for m in dados["maternidades"]}
        if any(m.get("conjuntos") != [grupo] for m in dados["maternidades"]):
            problemas.append(f"{p}: unidade com marca de outro grupo")
        outros_nomes = [x["nome"] for k, x in GRUPOS.items() if k != grupo] + ["Estratégicas"]
        for m in dados["maternidades"]:
            if any(o in m["nome"] for o in outros_nomes):
                problemas.append(f"{p}: nome de outro grupo no nome da unidade ({m['nome']})")
        if f'const GRUPO_PAINEL = "{grupo}"' not in html:
            problemas.append(f"{p}: sem a constante do grupo")
        # pontos de contexto do mapa (demais estabelecimentos): há homônimos de unidades do painel em outros
        # municípios (ex.: Hospital Santa Isabel de Ubá/MG); o nome só conta como problema se não for de um deles
        j = html.index("const PONTOS = ") + len("const PONTOS = ")
        pontos = json.JSONDecoder().raw_decode(html, j)[0]
        nomes_contexto = {pt["nome"] for pt in pontos}
        if {str(pt["cnes"]).zfill(7) for pt in pontos} & {m["cnes"] for m in completos[p]}:
            problemas.append(f"{p}: unidade do painel completo entre os pontos de contexto")
        for m in completos[p]:
            if m["cnes"] in dentro:
                continue
            if f'"cnes":"{m["cnes"]}"' in html:
                problemas.append(f"{p}: CNES {m['cnes']} de outro grupo na página")
            if m["nome"] not in nomes_contexto and json.dumps(m["nome"], ensure_ascii=False) in html:
                problemas.append(f"{p}: nome de unidade de outro grupo na página ({m['nome']})")
    html = le(os.path.join(SAIDA, g["pasta"], "habilitacoes", "index.html"))
    dados, _, _ = dados_embutidos(html, "habilitacoes")
    if any(m.get("grupos") != [grupo] for m in dados["maternidades"]) or list(dados["grupos"]) != [grupo]:
        problemas.append("habilitacoes: marca de outro grupo")
    n = {p: len(por_painel[p]) for p in PAINEIS}
    if len(set(n.values())) != 1 or len(dados["maternidades"]) != n["nascimentos"]:
        problemas.append(f"número de unidades diferente entre os painéis: {n}, perfil e estrutura {len(dados['maternidades'])}")
    for arq in ("index.html", "nascimentos/index.html", "internacao/index.html", "mortalidade/index.html", "habilitacoes/index.html"):
        t = le(os.path.join(SAIDA, g["pasta"], arq))
        if "anamazza.github.io/Indicadores_Brasil" in t:
            problemas.append(f"{arq}: endereço do painel completo")
        # nenhuma página da réplica pode apontar para fora da própria pasta (acima dela fica o painel geral)
        sobe = 'href="../"' if arq == "index.html" else 'href="../../'
        if sobe in t or 'href="/' in t:
            problemas.append(f"{arq}: link para fora da réplica")
    if problemas:
        raise SystemExit(f"ERRO na réplica {g['pasta']}:\n  " + "\n  ".join(problemas[:20]))
    return n["nascimentos"], len(dados["demais"])


if __name__ == "__main__":
    for grupo, g in GRUPOS.items():
        pasta = os.path.join(SAIDA, g["pasta"])
        if os.path.isdir(pasta):
            for sub in PAINEIS + ["habilitacoes", "icons"]:
                shutil.rmtree(os.path.join(pasta, sub), ignore_errors=True)
        completos, por_painel = {}, {}
        for p in PAINEIS:
            por_painel[p] = painel_indicadores(p, grupo, g, completos)
        estrutura = painel_estrutura(grupo, g)
        pagina_principal(g)
        n, demais = confere(grupo, g, completos, por_painel, estrutura)
        grava(os.path.join(pasta, "replica.json"), json.dumps({
            "grupo": grupo, "nome": g["nome"], "geradoEm": date.today().isoformat(), "unidades": n,
            "origem": impressoes()}, ensure_ascii=False, indent=1))
        tam = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(pasta) for f in fs) // 1024
        print(f"{g['pasta']}: {n} maternidades do grupo {g['nome']} nos quatro painéis; no Perfil e Estrutura, {demais} demais "
              f"unidades do CNES; {tam} KB em {pasta}")
    print("Réplicas conferidas: nenhuma unidade de outro grupo nos painéis de indicadores.")
