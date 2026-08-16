# nl-audit — caixa de auditoria dos repos

Ferramentas que respondem, por comando, **"meus repositórios estão no estado que eu
decidi?"**. Nasceu do ticket `vgrosetti-maker/nordleads-site#4`, na rodada de redução de
risco de 10/08/2026.

Isto é **caixa de ferramentas versionada**, não um site: nada aqui é publicado. Mora fora
dos repos de marca de propósito — o auditor precisa ver a conta inteira, não um repo só.

## O que tem aqui

| Arquivo | O que faz |
|---|---|
| `audit_repos.py` | Invariantes da conta GitHub (5: alertas ligados · default branch = branch de produção declarada · `.gitignore` cobre segredo onde há função serverless · endereço canônico do HTML confere com a resposta real do host · workflow de CI **executou** de verdade — API de Actions, não arquivo `.yml` em disco) |
| `check_exposure.py` | Cruza o repo com o que está no ar e acusa material interno exposto |
| `tests/` | Suíte dos dois (`python -m unittest discover -s tests`) |

## Uso

```bash
python audit_repos.py                      # recorte de produção (10 repos)
python audit_repos.py --recorte kurata-site,atlas-os   # subconjunto declarado
```

Exige o `gh` já autenticado. Não pede nem lê credencial: se o `gh` não responder, sai **2**
dizendo isso, em vez de fingir que auditou.

**Códigos de saída** — o formato que um gate de CI esperaria:

- `0` — todos os repos do recorte no estado desejado
- `1` — pelo menos uma violação (cada uma impressa com repo e motivo)
- `2` — não deu para observar (`gh` fora do ar ou sem auth)

**Quem roda isto sozinho, sem o Vitor na máquina:** `.github/workflows/audit.yml`,
neste repo. Cron diário (06:00 UTC) + `workflow_dispatch` para rodar sob demanda.
Deixou de ser gate de honra — a corrida fica registrada na aba Actions do
`nl-audit`, então "existe o arquivo" virou "existe a execução" (a mesma invariante
5ª que o próprio `audit_repos.py` cobra dos outros 10 repos, agora aplicada a si).

**Passo de 2 minutos que só o Vitor pode dar:** o `GITHUB_TOKEN` padrão do Actions
só enxerga o próprio repo (`nl-audit`); o auditor precisa ler os outros 9. Criar um
PAT clássico com escopo `repo` em <https://github.com/settings/tokens>, depois
`gh secret set GH_AUDIT_PAT --repo vgrosetti-maker/nl-audit` (cola só no prompt
oculto do terminal). Sem isso o workflow roda, mas falha cedo com uma mensagem
clara (`::error::secret GH_AUDIT_PAT ausente`) em vez de fingir sucesso.

## A invariante do ar (4ª)

`"existe no git"` não é `"está publicado"`. Só é cobrada em repo com `site=True` no
`DECLARADO`: o endereço canônico sai do HTML do próprio repo (fonte: `gh api contents`) e é
conferido contra a resposta real do host. Verde é **200**. Host que não responde (DNS que não
resolve, timeout, conexão recusada) é violação com motivo próprio — nunca verde. Repo de site
sem canonical nenhum aparece nomeado, e é dispensável com motivo escrito: foi o que sobrou
nos dois repos parados sem previsão de deploy.

## As três regras que este auditor segue

1. **Lista tudo, filtra depois.** A saída mostra os repos **todos** da conta; os de fora do
   recorte aparecem marcados `fora do recorte` e não condenam ninguém. Filtro desenhado
   sobre o que eu espero achar não é evidência.
2. **Exceção é dado, não condicional.** Toda exceção mora no dicionário `EXCECOES` com
   motivo escrito, e sai impressa no relatório. Exceção que some em silêncio vira ruído
   ignorado na primeira semana.
3. **"Não sei" nunca é "está ok".** Se a coleta falhar (o `gh` não responder 204 nem 404),
   o repo vira **violação** com motivo próprio, não fica verde. Exceção declarada dispensa
   estado observado e aceito; ela não cobre coleta que falhou.
4. **Detector sem teste negativo não prova nada.** A suíte tem os modos de falha injetados
   de propósito, e o comando real foi rodado contra um repo com alerta desligado de
   verdade — não só contra o estado bonito.

## Teste negativo — como reproduzir

Cada invariante tem que ter um. Duas das três nem precisam mexer em repo nenhum, porque o
estado errado existe de verdade em algum lugar da conta.

```bash
# 1. alertas — repo fora do recorte com alertas desligados de verdade
python audit_repos.py --recorte nl-central   # esperado: VIOLACAO alertas, exit 1

# 2. branch — trocar a declaração (não o repo) e ver o auditor acusar a divergência
#    em DECLARADO, ponha nordleads-site como "main"; esperado:
#    VIOLACAO branch  default branch e `consolidacao`, a de producao declarada e `main`
#    DESFAZER pela substituição inversa. Nunca com `git checkout <arquivo>`: se o
#    trabalho não estiver commitado, isso apaga a implementação inteira (aconteceu
#    em 10/08/2026). Commite antes de injetar defeito.

# 3. gitignore — apontar para um repo serverless sem cobertura de `.env.*`
#    (em 10/08 eram financas-painel e automacao-dm; os dois foram consertados)

# 4. ar — em DECLARADO, marcar site=True num repo parado e tirar a exceção dele;
#    esperado: VIOLACAO ar  canonical https://... responde 404, nao 200
#    Foi assim que a invariante nasceu vermelha em 10/08: kurata-site e
#    chosenbynathalia-site declaravam no HTML um endereço que devolvia 404.

python audit_repos.py                        # esperado: verde, exit 0
```

### check_exposure.py — negativo por servidor local

O defeito real que o script existe para pegar é **deploy de pasta inteira, sem lista
branca**. Dá para reproduzir esse defeito sem publicar nada: sirva o repo inteiro e
aponte o check para ele.

```bash
cd projetos/nordleads-site && python -m http.server 8765 --bind 127.0.0.1 &
python tools/nl-audit/check_exposure.py http://127.0.0.1:8765 projetos/nordleads-site --all
# esperado: 30 EXPOSTO (CLAUDE.md, .gitignore, .github/workflows, _orquestra/…), exit 1
#           + "acessíveis e esperados: 49"
python tools/nl-audit/check_exposure.py https://nordleads.org projetos/nordleads-site --all
# esperado: exit 0, "acessíveis e esperados: 41" — o mesmo site, com lista branca
```

Rodado em 10/08/2026: negativo 30/exit 1, positivo 0/exit 0. Se os dois saírem iguais,
o detector está quebrado.

**Duas correções nascidas desse negativo (10/08/2026):**

1. `--all` chamava de exposição **todo** arquivo acessível e saía 1 — em nordleads-site e
   brumesthetics-site acusou 41 e 70 arquivos que são o site (HTML, CSS, `.webp`,
   `sitemap.xml`). Gate assim reprova deploy saudável e ensina a ignorar o vermelho.
   Agora exposição = acessível **E** interno; o resto é contagem informativa.
2. `.env` na raiz **não era testado**: `splitext(".env")` devolve extensão vazia e o nome
   não estava em `SUSPEITOS_NOME`, então `.env`, `.env.local` e `.env.production`
   escapavam do filtro. Justo o arquivo que mais importa. Coberto em `tests/test_exposure.py`.

Se algum dia o negativo e o positivo saírem iguais, o auditor está quebrado — conserte antes
de confiar no verde.
