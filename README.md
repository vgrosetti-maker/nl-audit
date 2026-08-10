# nl-audit — caixa de auditoria dos repos

Ferramentas que respondem, por comando, **"meus repositórios estão no estado que eu
decidi?"**. Nasceu do ticket `vgrosetti-maker/nordleads-site#4`, na rodada de redução de
risco de 10/08/2026.

Isto é **caixa de ferramentas versionada**, não um site: nada aqui é publicado. Mora fora
dos repos de marca de propósito — o auditor precisa ver a conta inteira, não um repo só.

## O que tem aqui

| Arquivo | O que faz |
|---|---|
| `audit_repos.py` | Invariantes da conta GitHub (hoje: alertas de dependência ligados) |
| `check_exposure.py` | Cruza o repo com o que está no ar e acusa material interno exposto |
| `tests/` | Suíte do `audit_repos.py` (`python -m unittest discover -s tests`) |

## Uso

```bash
python audit_repos.py                      # recorte de produção (10 repos)
python audit_repos.py --recorte kurata-site,atlas-os   # subconjunto declarado
```

Exige o `gh` já autenticado. Não pede nem lê credencial: se o `gh` não responder, sai **2**
dizendo isso, em vez de fingir que auditou.

**Códigos de saída** — é isso que serve de gate de CI:

- `0` — todos os repos do recorte no estado desejado
- `1` — pelo menos uma violação (cada uma impressa com repo e motivo)
- `2` — não deu para observar (`gh` fora do ar ou sem auth)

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

O de ponta a ponta não precisa mexer em repo nenhum: os repos fora do recorte estão com
alertas desligados de verdade, então basta apontar o recorte para um deles.

```bash
python audit_repos.py --recorte nl-central   # esperado: VIOLACAO nl-central, exit 1
python audit_repos.py                        # esperado: verde, exit 0
```

Se algum dia os dois saírem iguais, o auditor está quebrado — conserte antes de confiar no
verde.
