# -*- coding: utf-8 -*-
"""Higiene estática das skills instaladas (front-matter, referências, portabilidade).

Este arquivo substitui o rascunho efêmero que vivia em /tmp/scan_skills.py e que
deu DOIS falsos positivos medidos em 15/08/2026:

1. `superpowers:writing-plans` foi acusado de "referência inexistente:
   exact/path/to/test.py". Era texto ILUSTRATIVO dentro de crase, ensinando o
   formato de um plano. Caminho de exemplo não é dependência.
2. `claude-seo:seo-backlinks` foi acusado de "referência inexistente:
   references/backlink-quality.md". O arquivo EXISTE, em
   `skills/seo/references/backlink-quality.md` — é referência compartilhada entre
   as skills do plugin, declarada assim na própria SKILL.md. O defeito real é
   outro e menor: a linha 121 escreve o caminho relativo ao dir da skill.

Daí as duas regras que este scan carrega: exemplo ilustrativo não é achado, e
"não existe ao lado da skill" não é a mesma coisa que "não existe". Um scan que
não separa os dois transforma doc alheia em fila de trabalho falsa.

Uso:
    python scan_skills.py                 # relatório humano
    python scan_skills.py --json          # saída para outra ferramenta
    python scan_skills.py --raiz <dir>    # limita a uma árvore (usado nos testes)
"""
import argparse
import json
import os
import re
import sys

RAIZES_PADRAO = (
    os.path.expanduser(r"~\.claude\skills"),
    os.path.expanduser(r"~\.claude\plugins\cache"),
)

# Severidade: 'quebra' = a skill referencia algo que não existe em lugar nenhum.
# 'aviso' = existe, mas o caminho escrito não resolve a partir da skill.
QUEBRA, AVISO = "quebra", "aviso"

# Marcadores de caminho didático. Um ref com qualquer um destes é exemplo, não
# dependência — foi o falso positivo nº 1.
MARCAS_ILUSTRATIVAS = (
    "path/to/", "path\\to\\", "your_", "your-", "<", "${", "$(", "{{",
    "caminho/para/", "example.com", "...",
)
NOMES_ILUSTRATIVOS = {"file.py", "test.py", "foo.py", "bar.py", "example.md",
                      "arquivo.md", "algo.md", "nome.md"}

# Referência dentro de crase simples só conta se apontar para uma pasta de
# recurso de verdade. Fora dessas pastas, é prosa.
PASTAS_DE_RECURSO = ("references/", "scripts/", "assets/", "templates/",
                     "examples/", "data/", "schema/", "hooks/")

# Artefato do SITE que a skill audita, não recurso que a skill carrega.
# `web-quality-skills` cita robots.txt/llms.txt como coisa a conferir no alvo;
# cobrar esses arquivos dentro da pasta da skill é falso positivo.
ARTEFATOS_DO_ALVO = {"robots.txt", "llms.txt", "sitemap.xml", "humans.txt",
                     "ads.txt", "security.txt", "manifest.json", "favicon.ico",
                     "netlify.toml", "package.json", "sw.js"}

RE_REF = re.compile(
    r"`([^`\n]{2,160}?)`|\]\(([^)\s]{2,160}?)\)"
)
RE_ABS_ESTRANHO = re.compile(
    r"(?:/home/[A-Za-z0-9._-]+|/Users/(?!vitor\b)[A-Za-z0-9._-]+"
    r"|[A-Z]:\\Users\\(?!vitor\b)[A-Za-z0-9._-]+)"
)


def eh_ilustrativa(ref):
    """Caminho de exemplo em documentação, não dependência real."""
    baixo = ref.lower()
    if any(m in baixo for m in MARCAS_ILUSTRATIVAS):
        return True
    if os.path.basename(baixo) in NOMES_ILUSTRATIVOS:
        return True
    return False


def sem_ancora(ref):
    """`references/A11Y-PATTERNS.md#skip-link` aponta para um arquivo que
    EXISTE; a âncora é seção dentro dele. Some antes de qualquer exists()."""
    if not ref or ref.startswith("#"):
        return ref
    return re.split(r"[#?]", ref, 1)[0].rstrip()


def parece_caminho(ref):
    """Distingue `references/x.md` de prosa em crase como `--json` ou `npm run`."""
    if not ref or ref.startswith(("-", "#", "@")) or " " in ref.strip():
        return False
    if "\n" in ref or "://" in ref:
        return False
    normal = ref.replace("\\", "/")
    # pasta de recurso ganha: `assets/robots.txt` é arquivo da skill mesmo
    if normal.startswith(PASTAS_DE_RECURSO):
        return True
    if os.path.basename(normal) in ARTEFATOS_DO_ALVO:
        return False
    # `/llms.txt` é caminho de URL na raiz do site auditado, não recurso local
    if normal.startswith("/"):
        return False
    # nome solto (`robots.txt`, `README.md`) é prosa: recurso de skill mora
    # numa pasta, então exigir pelo menos um separador
    if "/" not in normal:
        return False
    # caminho relativo com extensão de arquivo de recurso
    return bool(re.match(r"^[\w./-]+\.(md|py|json|sh|ps1|txt|ya?ml|js|mjs|css)$", normal))


def extrair_refs(texto):
    """Refs candidatas de uma SKILL.md, sem duplicata e em ordem estável."""
    vistos, saida = set(), []
    for m in RE_REF.finditer(texto):
        ref = sem_ancora((m.group(1) or m.group(2) or "").strip())
        if not parece_caminho(ref) or ref in vistos:
            continue
        vistos.add(ref)
        saida.append(ref)
    return saida


def achar_raiz_plugin(skill_dir):
    """Sobe até a pasta que contém `skills/` — a raiz onde vivem os recursos
    compartilhados entre skills irmãs."""
    d = os.path.abspath(skill_dir)
    for _ in range(6):
        pai = os.path.dirname(d)
        if os.path.basename(d).lower() == "skills":
            return pai
        if pai == d:
            break
        d = pai
    return os.path.dirname(os.path.abspath(skill_dir))


def classificar_ref(ref, skill_dir, raiz_plugin=None):
    """'ok' | 'ilustrativa' | 'fora_da_skill' | 'ausente'."""
    if eh_ilustrativa(ref):
        return "ilustrativa"
    alvo = ref.replace("\\", "/").lstrip("./")
    if os.path.exists(os.path.join(skill_dir, alvo)):
        return "ok"
    raiz = raiz_plugin or achar_raiz_plugin(skill_dir)
    # o mesmo recurso, compartilhado por outra skill do mesmo plugin
    for base, _dirs, _arqs in os.walk(raiz):
        if os.path.exists(os.path.join(base, alvo)):
            return "fora_da_skill"
    return "ausente"


def problemas_front_matter(texto):
    """Front-matter ausente/incompleto — o que impede a skill de ser indexada."""
    probs = []
    if not texto.startswith("---"):
        return ["sem front-matter (não carrega)"]
    fm = texto.split("---", 2)[1] if texto.count("---") >= 2 else ""
    if not re.search(r"^name:", fm, re.M):
        probs.append("front-matter sem 'name:'")
    if not re.search(r"^description:", fm, re.M):
        probs.append("front-matter sem 'description:'")
    return probs


def auditar_skill(caminho):
    """Lista de achados (dict) de uma SKILL.md. Vazio = skill limpa."""
    d = os.path.dirname(caminho)
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            texto = f.read()
    except OSError as e:
        return [{"tipo": "ilegivel", "sev": QUEBRA, "detalhe": str(e)}]

    achados = [{"tipo": "front-matter", "sev": QUEBRA, "detalhe": p}
               for p in problemas_front_matter(texto)]
    raiz = achar_raiz_plugin(d)
    for ref in extrair_refs(texto):
        estado = classificar_ref(ref, d, raiz)
        if estado == "ausente":
            achados.append({"tipo": "ref-ausente", "sev": QUEBRA, "detalhe": ref})
        elif estado == "fora_da_skill":
            achados.append({"tipo": "ref-fora-da-skill", "sev": AVISO,
                            "detalhe": f"{ref} (existe no plugin, não ao lado da skill)"})
    for ab in sorted(set(RE_ABS_ESTRANHO.findall(texto))):
        achados.append({"tipo": "caminho-de-outra-maquina", "sev": AVISO, "detalhe": ab})
    return achados


def varrer(raizes):
    resultado = {}
    for raiz in raizes:
        if not os.path.isdir(raiz):
            continue
        for base, _dirs, arqs in os.walk(raiz):
            if "SKILL.md" in arqs:
                p = os.path.join(base, "SKILL.md")
                resultado[p] = auditar_skill(p)
    return resultado


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raiz", action="append", default=None)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--quebras", action="store_true",
                    help="só o que impede a skill de funcionar")
    a = ap.parse_args(argv)

    res = varrer(a.raiz or RAIZES_PADRAO)
    if a.quebras:
        res = {k: [x for x in v if x["sev"] == QUEBRA] for k, v in res.items()}
    sujas = {k: v for k, v in res.items() if v}

    if a.json:
        print(json.dumps({"total": len(res), "com_achado": len(sujas), "itens": sujas},
                         ensure_ascii=False, indent=2))
    else:
        print(f"SKILL.md varridas: {len(res)} | com achado: {len(sujas)}")
        for p, achados in sorted(sujas.items()):
            print(f"\n### {os.path.basename(os.path.dirname(p))}")
            print(f"    {p}")
            for x in achados:
                print(f"    [{x['sev']}] {x['tipo']}: {x['detalhe']}")
    return 1 if any(x["sev"] == QUEBRA for v in sujas.values() for x in v) else 0


if __name__ == "__main__":
    sys.exit(main())
