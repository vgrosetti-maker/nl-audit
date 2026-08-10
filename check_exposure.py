#!/usr/bin/env python3
"""
check_exposure.py — o que está VERSIONADO num repo e ACESSÍVEL no site publicado.

Nasceu em 27/07/2026, depois que beaf.netlify.app expôs supabase/migrations.sql
(schema + RLS), docs/AUDITORIA.md, tests/rls.test.mjs, tests/security.test.mjs,
tests/fixtures/ e tools/review-shots/ — num app que trata ficha de cliente.
A causa era deploy de pasta inteira, sem lista branca.

Uso:
    python check_exposure.py <url> <caminho-do-repo> [--all]

    --all  testa TODOS os arquivos versionados (lento), não só os suspeitos.

Sai com código 1 se achar exposição, para poder virar gate de CI.

Duas armadilhas que este script evita de propósito, porque já produziram
diagnóstico errado antes:

1. STATUS NÃO PROVA NADA. Um site com catch-all responde 200 e devolve a home
   para qualquer caminho. Aqui todo 200 é comparado com o corpo da home e com o
   de um caminho garantidamente inexistente; se for igual, não é exposição.
2. DIRETÓRIO SEM INDEX dá 404 mesmo com os arquivos dentro acessíveis. Por isso
   se testa ARQUIVO, nunca pasta.
"""
import subprocess, sys, urllib.request, urllib.error, hashlib, os, random

SUSPEITOS_EXT = {".sql", ".md", ".csv", ".xlsx", ".xls", ".env", ".sh",
                 ".log", ".bak", ".yml", ".yaml", ".toml", ".lock"}
SUSPEITOS_DIR = {"docs", "tests", "test", "tools", "supabase", "scripts",
                 "sales", "marketing", "crm", "catalog", "_design",
                 "_orquestra", ".impeccable", ".github", "migrations"}
SUSPEITOS_NOME = {"package.json", "package-lock.json", "CLAUDE.md", "AGENTS.md",
                  "README.md", "netlify.toml", ".gitignore", ".gitattributes"}

UA = {"User-Agent": "Mozilla/5.0 (check-exposure)"}


def buscar(url, timeout=15):
    try:
        r = urllib.request.Request(url, headers=UA)
        x = urllib.request.urlopen(r, timeout=timeout)
        return x.getcode(), x.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:
        return 0, b""


def versionados(repo):
    out = subprocess.run(["git", "-C", repo, "ls-files"],
                         capture_output=True, text=True)
    return [l.strip() for l in out.stdout.splitlines() if l.strip()]


def suspeito(caminho):
    partes = caminho.split("/")
    if partes[0] in SUSPEITOS_DIR:
        return True
    if os.path.basename(caminho) in SUSPEITOS_NOME:
        return True
    return os.path.splitext(caminho)[1].lower() in SUSPEITOS_EXT


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    todos = "--all" in sys.argv
    if len(args) < 2:
        print(__doc__)
        sys.exit(2)
    base, repo = args[0].rstrip("/"), args[1]

    cod_home, home = buscar(base + "/")
    if cod_home != 200:
        print("AVISO: home respondeu %s" % cod_home)
    _, lixo = buscar("%s/nao-existe-%d" % (base, random.randint(10**6, 10**9)))
    baselines = {hashlib.md5(b).hexdigest() for b in (home, lixo) if b}

    arquivos = versionados(repo)
    alvo = arquivos if todos else [f for f in arquivos if suspeito(f)]
    print("repo: %s" % repo)
    print("site: %s" % base)
    print("versionados: %d | testando: %d%s\n" %
          (len(arquivos), len(alvo), "" if todos else " (suspeitos; use --all para tudo)"))

    expostos = []
    for f in alvo:
        cod, corpo = buscar("%s/%s" % (base, f))
        if cod == 200 and corpo and hashlib.md5(corpo).hexdigest() not in baselines:
            expostos.append((f, len(corpo)))
            print("  EXPOSTO  %-55s %d bytes" % (f, len(corpo)))

    print()
    if expostos:
        print("RESULTADO: %d arquivo(s) interno(s) acessíveis publicamente." % len(expostos))
        print("Corrija a lista branca em scripts/build-site.sh e republique.")
        sys.exit(1)
    print("RESULTADO: nada interno acessível entre os %d testados." % len(alvo))


if __name__ == "__main__":
    main()
