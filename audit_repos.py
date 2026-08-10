#!/usr/bin/env python3
"""audit_repos.py — invariantes da conta GitHub, repo a repo.

Irmão do check_exposure.py: mesmo contrato de saída (lista legível, RESULTADO
final, exit 1 quando há violação), mesma doutrina — o auditor não adivinha nada,
compara o estado observado com um estado desejado declarado em dado.
"""
import json
import re
import subprocess
import sys
from collections import namedtuple

OWNER = "vgrosetti-maker"

# O recorte da rodada de reducao de risco (grill de 10/08/2026, decisao 2 do bastao).
# Repo da conta que nao esta aqui aparece no relatorio marcado "fora do recorte" e
# nao condena ninguem: o auditor audita o que o Vitor decidiu auditar.
RECORTE = [
    "nordleads-site", "brumesthetics-site", "nordvask-site",
    "atlas-os", "motor-conversao", "financas-painel", "automacao-dm",
    "beaf-site", "chosenbynathalia-site", "kurata-site",
]

# Excecao mora AQUI, em dado, com motivo escrito - nunca como condicional escondida
# no codigo. Toda excecao aplicada sai impressa no relatorio; nenhuma some em silencio.
EXCECOES = {}

Violacao = namedtuple("Violacao", "repo motivo")
Dispensa = namedtuple("Dispensa", "repo motivo")
Linha = namedtuple("Linha", "repo no_recorte estado")
Relatorio = namedtuple("Relatorio", "violacoes dispensados linhas")

ESTADO = {True: "alertas ON", False: "alertas OFF", None: "nao observado"}


def avaliar(repos_da_conta, observado, recorte, excecoes):
    violacoes, dispensados = [], []
    for nome in recorte:
        if nome not in repos_da_conta:
            violacoes.append(Violacao(nome, "no recorte, mas nao existe na conta"))
            continue
        estado = observado.get(nome)
        if estado is True:
            continue
        if estado is None:
            # "nao sei" nunca conta como "esta ok", e excecao nao cobre isto:
            # excecao dispensa estado observado e aceito, nao coleta que falhou.
            violacoes.append(Violacao(nome, "estado nao observado (o gh nao respondeu)"))
            continue
        if nome in excecoes:
            dispensados.append(Dispensa(nome, excecoes[nome]))
        else:
            violacoes.append(Violacao(nome, "alertas de dependencia desligados"))

    linhas = [Linha(nome, nome in recorte, ESTADO[observado.get(nome)])
              for nome in sorted(repos_da_conta)]
    return Relatorio(violacoes=violacoes, dispensados=dispensados, linhas=linhas)


def render(rel):
    saida = ["repos da conta: %d | no recorte: %d\n"
             % (len(rel.linhas), sum(1 for l in rel.linhas if l.no_recorte))]
    for l in rel.linhas:
        marca = "  [recorte]" if l.no_recorte else "  fora do recorte"
        saida.append("%-18s %-32s %s" % (marca, l.repo, l.estado))

    if rel.dispensados:
        saida.append("\nExcecoes declaradas (nao viram violacao, mas nao somem):")
        for d in rel.dispensados:
            saida.append("  DISPENSADO  %-32s %s" % (d.repo, d.motivo))

    saida.append("")
    if rel.violacoes:
        for v in rel.violacoes:
            saida.append("  VIOLACAO  %-32s %s" % (v.repo, v.motivo))
        saida.append("\nRESULTADO: %d repo(s) fora do estado desejado."
                     % len(rel.violacoes))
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
    r = _gh(["repo", "list", owner, "--limit", "1000", "--json", "name"])
    if r.returncode != 0:
        raise ColetaFalhou("gh nao respondeu (autenticado?): %s" % r.stderr.strip())
    return [x["name"] for x in json.loads(r.stdout)]


STATUS = re.compile(r"^HTTP/[\d.]+\s+(\d{3})")


def alertas_ligados(repo, owner=OWNER):
    """204 = ligado, 404 = desligado. Qualquer outra coisa e None: nao observado.

    Le o status line de verdade, nao procura o numero solto na mensagem - assim
    mudanca de texto do gh vira "nao observado" (que grita) e nao um falso verde.
    """
    r = _gh(["api", "-i", "repos/%s/%s/vulnerability-alerts" % (owner, repo)])
    for linha in (r.stdout or "").splitlines():
        m = STATUS.match(linha.strip())
        if m:
            return {"204": True, "404": False}.get(m.group(1))
    return None


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    recorte = RECORTE
    if "--recorte" in argv:  # audita um subconjunto declarado na linha de comando
        alvo = argv.index("--recorte") + 1
        if alvo >= len(argv):
            print("ERRO: --recorte exige a lista de repos (ex.: --recorte a,b)")
            return 2
        recorte = [x.strip() for x in argv[alvo].split(",") if x.strip()]

    orfas = sorted(set(EXCECOES) - set(recorte))
    if orfas:  # excecao com typo nunca dispensaria nada, e em silencio
        print("ERRO: excecao declarada para repo fora do recorte: %s" % ", ".join(orfas))
        return 2

    try:
        conta = repos_da_conta()
        observado = {nome: alertas_ligados(nome) for nome in recorte if nome in conta}
    except ColetaFalhou as e:
        print("ERRO: %s. Nada foi auditado." % e)
        return 2

    rel = avaliar(conta, observado, recorte, EXCECOES)
    print(render(rel))
    return codigo_saida(rel)


if __name__ == "__main__":
    sys.exit(main())
