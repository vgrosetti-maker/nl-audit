#!/usr/bin/env python3
"""audit_repos.py — invariantes da conta GitHub, repo a repo.

Irmão do check_exposure.py: mesmo contrato de saída (lista legível, RESULTADO
final, exit 1 quando há violação), mesma doutrina — o auditor não adivinha nada,
compara o estado observado com um estado desejado declarado em dado.

Invariantes de hoje, por repo do recorte:
  1. alertas    — alertas de dependência ligados (ticket nordleads-site#4)
  2. branch     — o default branch é a branch de produção declarada (#5)
  3. gitignore  — repo com função serverless ignora arquivo de segredo (#5)
"""
import base64
import json
import re
import subprocess
import sys
from collections import namedtuple

OWNER = "vgrosetti-maker"

Declaracao = namedtuple("Declaracao", "branch_producao serverless")
Observado = namedtuple("Observado", "alertas branch_default gitignore")

# O recorte da rodada de reducao de risco (grill de 10/08/2026, decisao 2 do bastao).
# Repo da conta que nao esta aqui aparece no relatorio marcado "fora do recorte" e
# nao condena ninguem: o auditor audita o que o Vitor decidiu auditar.
#
# `branch_producao` e DADO DECLARADO, nao `main` presumido: dois repos usam `master`.
# `serverless` diz se o repo tem funcao rodando com credencial (netlify/functions),
# que e o que torna a cobertura de segredo no .gitignore obrigatoria.
DECLARADO = {
    "nordleads-site":        Declaracao("consolidacao", serverless=True),
    "brumesthetics-site":    Declaracao("main",         serverless=False),
    "nordvask-site":         Declaracao("master",       serverless=False),
    "atlas-os":              Declaracao("main",         serverless=True),
    "motor-conversao":       Declaracao("main",         serverless=True),
    "financas-painel":       Declaracao("master",       serverless=True),
    "automacao-dm":          Declaracao("main",         serverless=True),
    "brum-fichas-app":       Declaracao("main",         serverless=True),
    "chosenbynathalia-site": Declaracao("main",         serverless=False),
    "kurata-site":           Declaracao("main",         serverless=False),
}

RECORTE = list(DECLARADO)

# Excecao mora AQUI, em dado, com motivo escrito - nunca como condicional escondida
# no codigo. A chave e (repo, invariante): excecao dispensa UM estado aceito, nao
# abre o repo inteiro. Toda excecao aplicada sai impressa no relatorio.
EXCECOES = {}

# Cada tupla e um requisito; os itens dela sao grafias aceitas do mesmo requisito.
# `.env` sozinho nao cobre `.env.local` nem `.env.production`, que sao justamente os
# arquivos que o Netlify CLI e o Vite escrevem na maquina.
PADROES_SEGREDO = ((".env", "*.env", "**/.env"), (".env.*", "*.env.*", "**/.env.*"))

Violacao = namedtuple("Violacao", "repo invariante motivo")
Dispensa = namedtuple("Dispensa", "repo invariante motivo")
Linha = namedtuple("Linha", "repo no_recorte alertas branch gitignore")
Relatorio = namedtuple("Relatorio", "violacoes dispensados linhas")

DESCONHECIDO = Observado(alertas=None, branch_default=None, gitignore=None)


def falta_cobertura(texto):
    """Devolve os padroes de segredo que o .gitignore NAO cobre (lista vazia = ok)."""
    linhas = {l.strip() for l in texto.splitlines()
              if l.strip() and not l.strip().startswith("#")}
    return [alts[0] for alts in PADROES_SEGREDO if not linhas.intersection(alts)]


def avaliar(repos_da_conta, observado, recorte, declarado, excecoes):
    """Estado observado + estado declarado -> veredito. Funcao pura, sem I/O."""
    violacoes, dispensados = [], []

    def julga(repo, invariante, ok, motivo, observou=True):
        if ok:
            return
        if not observou:  # "nao sei" nunca conta como "esta ok", e excecao nao cobre
            violacoes.append(Violacao(repo, invariante, motivo))
            return
        if (repo, invariante) in excecoes:
            dispensados.append(Dispensa(repo, invariante, excecoes[(repo, invariante)]))
        else:
            violacoes.append(Violacao(repo, invariante, motivo))

    for nome in recorte:
        if nome not in repos_da_conta:
            violacoes.append(Violacao(nome, "conta", "no recorte, mas nao existe na conta"))
            continue
        est = observado.get(nome, DESCONHECIDO)

        julga(nome, "alertas", est.alertas is True,
              "estado nao observado (o gh nao respondeu)" if est.alertas is None
              else "alertas de dependencia desligados",
              observou=est.alertas is not None)

        if nome not in declarado:
            # Auditar branch sem saber qual e a de producao seria adivinhacao.
            violacoes.append(Violacao(nome, "declaracao",
                                      "no recorte sem declaracao de branch de producao"))
            continue
        dec = declarado[nome]

        julga(nome, "branch", est.branch_default == dec.branch_producao,
              "default branch nao observado (declarada: %s)" % dec.branch_producao
              if est.branch_default is None else
              "default branch e `%s`, a de producao declarada e `%s`"
              % (est.branch_default, dec.branch_producao),
              observou=est.branch_default is not None)

        if dec.serverless:
            faltando = falta_cobertura(est.gitignore or "")
            julga(nome, "gitignore", est.gitignore is not None and not faltando,
                  ".gitignore nao observado" if est.gitignore is None else
                  ".gitignore nao cobre segredo: falta %s" % ", ".join(faltando),
                  observou=est.gitignore is not None)

    linhas = []
    for nome in sorted(repos_da_conta):
        no_recorte = nome in recorte
        est = observado.get(nome, DESCONHECIDO)
        dec = declarado.get(nome)
        if not no_recorte:
            linhas.append(Linha(nome, False, "nao observado", "-", "-"))
            continue
        alertas = {True: "alertas ON", False: "alertas OFF"}.get(est.alertas, "nao observado")
        if dec is None:
            branch = "%s (sem declaracao)" % (est.branch_default or "?")
        elif est.branch_default is None:
            branch = "nao observado (quer %s)" % dec.branch_producao
        elif est.branch_default == dec.branch_producao:
            branch = est.branch_default
        else:
            branch = "%s != %s" % (est.branch_default, dec.branch_producao)
        if dec is None:
            gitignore = "?"
        elif not dec.serverless:
            gitignore = "n/a (sem serverless)"
        elif est.gitignore is None:
            gitignore = "nao observado"
        else:
            faltando = falta_cobertura(est.gitignore)
            gitignore = "ok" if not faltando else "falta %s" % ", ".join(faltando)
        linhas.append(Linha(nome, True, alertas, branch, gitignore))

    return Relatorio(violacoes=violacoes, dispensados=dispensados, linhas=linhas)


def render(rel):
    saida = ["repos da conta: %d | no recorte: %d\n"
             % (len(rel.linhas), sum(1 for l in rel.linhas if l.no_recorte)),
             "%-18s %-24s %-14s %-30s %s"
             % ("", "repo", "alertas", "branch (default/producao)", "gitignore")]
    for l in rel.linhas:
        marca = "  [recorte]" if l.no_recorte else "  fora do recorte"
        saida.append("%-18s %-24s %-14s %-30s %s"
                     % (marca, l.repo, l.alertas, l.branch, l.gitignore))

    if rel.dispensados:
        saida.append("\nExcecoes declaradas (nao viram violacao, mas nao somem):")
        for d in rel.dispensados:
            saida.append("  DISPENSADO  %-24s %-12s %s" % (d.repo, d.invariante, d.motivo))

    saida.append("")
    if rel.violacoes:
        for v in rel.violacoes:
            saida.append("  VIOLACAO  %-24s %-12s %s" % (v.repo, v.invariante, v.motivo))
        saida.append("\nRESULTADO: %d violacao(oes) em %d repo(s) do recorte."
                     % (len(rel.violacoes), len({v.repo for v in rel.violacoes})))
    else:
        saida.append("RESULTADO: os %d repos do recorte estao no estado desejado."
                     % sum(1 for l in rel.linhas if l.no_recorte))
    return "\n".join(saida)


def codigo_saida(rel):
    return 1 if rel.violacoes else 0


# --- adapter: fala com o gh. Nao decide nada aqui dentro, so coleta. -----------

class ColetaFalhou(Exception):
    """Nao deu para observar. Quem decide o que fazer com isso e o main(), nao o adapter."""


def _gh(args):
    try:
        return subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise ColetaFalhou("o comando `gh` nao esta no PATH")
    except subprocess.TimeoutExpired:
        raise ColetaFalhou("o `gh` travou (60s) em: gh %s" % " ".join(args))


def repos_da_conta(owner=OWNER):
    """{nome: default branch} da conta inteira - uma chamada, nao uma por repo."""
    r = _gh(["repo", "list", owner, "--limit", "1000", "--json", "name,defaultBranchRef"])
    if r.returncode != 0:
        raise ColetaFalhou("gh nao respondeu (autenticado?): %s" % r.stderr.strip())
    return {x["name"]: (x.get("defaultBranchRef") or {}).get("name")
            for x in json.loads(r.stdout)}


STATUS = re.compile(r"^HTTP/[\d.]+\s+(\d{3})")


def _status(saida):
    """Le o status line de verdade, nao procura o numero solto na mensagem - assim
    mudanca de texto do gh vira "nao observado" (que grita) e nao um falso verde."""
    for linha in (saida or "").splitlines():
        m = STATUS.match(linha.strip())
        if m:
            return m.group(1)
    return None


def alertas_ligados(repo, owner=OWNER):
    """204 = ligado, 404 = desligado. Qualquer outra coisa e None: nao observado."""
    r = _gh(["api", "-i", "repos/%s/%s/vulnerability-alerts" % (owner, repo)])
    return {"204": True, "404": False}.get(_status(r.stdout))


def gitignore(repo, owner=OWNER):
    """Texto do .gitignore do default branch. 404 = "" (observado: nao existe).

    Erro de outra natureza vira None, que o avaliar() trata como violacao — nunca
    como cobertura em dia.
    """
    r = _gh(["api", "-i", "repos/%s/%s/contents/.gitignore" % (owner, repo)])
    status = _status(r.stdout)
    if status == "404":
        return ""
    if status != "200":
        return None
    corpo = (r.stdout or "").split("\r\n\r\n", 1)[-1].split("\n\n", 1)[-1]
    try:
        return base64.b64decode(json.loads(corpo)["content"]).decode("utf-8", "replace")
    except (ValueError, KeyError):
        return None


def observar(recorte, conta):
    return {nome: Observado(alertas=alertas_ligados(nome),
                            branch_default=conta[nome],
                            gitignore=gitignore(nome))
            for nome in recorte if nome in conta}


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    recorte = RECORTE
    if "--recorte" in argv:  # audita um subconjunto declarado na linha de comando
        alvo = argv.index("--recorte") + 1
        if alvo >= len(argv):
            print("ERRO: --recorte exige a lista de repos (ex.: --recorte a,b)")
            return 2
        recorte = [x.strip() for x in argv[alvo].split(",") if x.strip()]

    orfas = sorted({r for r, _ in EXCECOES} - set(recorte))
    if orfas:  # excecao com typo nunca dispensaria nada, e em silencio
        print("ERRO: excecao declarada para repo fora do recorte: %s" % ", ".join(orfas))
        return 2

    try:
        conta = repos_da_conta()
        observado = observar(recorte, conta)
    except ColetaFalhou as e:
        print("ERRO: %s. Nada foi auditado." % e)
        return 2

    rel = avaliar(conta, observado, recorte, DECLARADO, EXCECOES)
    print(render(rel))
    return codigo_saida(rel)


if __name__ == "__main__":
    sys.exit(main())
