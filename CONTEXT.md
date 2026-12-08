# Vocabulário do nl-audit

- **skill** — pasta com um `SKILL.md`; a unidade que o scan varre.
- **referência** — caminho citado em crase ou como link dentro de um `SKILL.md`.
- **quebra** — referência que não existe em lugar nenhum (ou front-matter inválido); a skill trava no uso.
- **aviso** — referência que existe fora da pasta da skill (ou caminho de outra máquina); não trava, cheira mal.
- **ilustrativa** — caminho de exemplo na documentação; não é dependência.
- **gerado / saída** — caminho que a skill grava ou do repo alvo; não é insumo.
- **versão ativa** — a pasta de versão que o CLI carrega hoje: `installPath` do `installed_plugins.json` (ou maior semver, se ele sumiu); o resto do cache é ruído.
- **falso positivo** — achado que some quando abro o arquivo à mão; sete famílias já mortas, cada uma com fixture.
- **duas pontas** — toda invariante tem caso legítimo que não pode acusar e defeito injetado que tem que acusar.
- **fila de trabalho** — achado com dono: conserto, issue ou exceção declarada.
