"""Testes da decisão do auditor de repos (tickets nordleads-site#4 e #5).

O seam é `avaliar()`: função pura que recebe o estado JÁ OBSERVADO e devolve o
veredito. A coleta via `gh` não é testada aqui de propósito — é I/O, e quem prova
que ela funciona é o teste negativo de ponta a ponta exigido pelo ticket.
"""
import sys, os, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit_repos import Declaracao, Observado, avaliar, render, codigo_saida

GITIGNORE_OK = "node_modules/\n.env\n.env.*\n!.env.example\n"


def obs(alertas=True, branch="main", gitignore=GITIGNORE_OK):
    """Estado observado de um repo. Cada campo vira None quando a coleta falhou."""
    return Observado(alertas=alertas, branch_default=branch, gitignore=gitignore)


def dec(branch="main", serverless=True):
    return Declaracao(branch_producao=branch, serverless=serverless)


def motivos(rel, invariante=None):
    return [v.motivo for v in rel.violacoes
            if invariante is None or v.invariante == invariante]


class AlertaDeDependencia(unittest.TestCase):

    def test_recorte_que_cita_repo_inexistente_grita(self):
        """O modo de falha que faria o auditor mentir verde: o recorte envelhece,
        o repo foi renomeado ou apagado, e ninguém observa nada sobre ele. Isso é
        violação do auditor, não silêncio."""
        r = avaliar(
            repos_da_conta={"nordleads-site": "main"},
            observado={"nordleads-site": obs()},
            recorte=["nordleads-site", "repo-que-nao-existe-mais"],
            declarado={"nordleads-site": dec(), "repo-que-nao-existe-mais": dec()},
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["repo-que-nao-existe-mais"])
        self.assertIn("nao existe na conta", r.violacoes[0].motivo)

    def test_excecao_declarada_dispensa_o_repo_mas_aparece_com_motivo(self):
        """Exceção nunca some em silêncio: ela sai do balde de violação e entra
        num balde visível, carregando o motivo escrito."""
        r = avaliar(
            repos_da_conta={"nordvask-site": "master"},
            observado={"nordvask-site": obs(alertas=False, branch="master")},
            recorte=["nordvask-site"],
            declarado={"nordvask-site": dec(branch="master", serverless=False)},
            excecoes={("nordvask-site", "alertas"): "sem package.json, Dependabot e no-op hoje"},
        )
        self.assertEqual(r.violacoes, [])
        self.assertEqual(
            [(d.repo, d.motivo) for d in r.dispensados],
            [("nordvask-site", "sem package.json, Dependabot e no-op hoje")],
        )

    def test_repo_do_recorte_sem_alerta_e_violacao_nomeada(self):
        r = avaliar(
            repos_da_conta={"nordleads-site": "main", "kurata-site": "main"},
            observado={"nordleads-site": obs(), "kurata-site": obs(alertas=False)},
            recorte=["nordleads-site", "kurata-site"],
            declarado={"nordleads-site": dec(), "kurata-site": dec()},
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["kurata-site"])


class BranchDeProducao(unittest.TestCase):
    """Invariante nova #1: o default branch é a branch que vai ao ar.

    O modo de falha real (nordleads-site, até 10/08): o default era `main` e a
    produção era `consolidacao` — clone e religação de Netlify caíam na branch errada.
    """

    def test_default_diferente_da_declarada_e_violacao_com_as_duas_branches(self):
        r = avaliar(
            repos_da_conta={"nordleads-site": "main"},
            observado={"nordleads-site": obs(branch="main")},
            recorte=["nordleads-site"],
            declarado={"nordleads-site": dec(branch="consolidacao")},
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["nordleads-site"])
        motivo = motivos(r, "branch")[0]
        self.assertIn("main", motivo)          # o observado
        self.assertIn("consolidacao", motivo)  # o declarado

    def test_master_declarado_nao_e_violacao(self):
        """A branch de producao e dado declarado, nao `main` hardcoded: dois repos
        do recorte usam `master` e estao certos assim."""
        r = avaliar(
            repos_da_conta={"nordvask-site": "master", "financas-painel": "master"},
            observado={"nordvask-site": obs(branch="master"),
                       "financas-painel": obs(branch="master")},
            recorte=["nordvask-site", "financas-painel"],
            declarado={"nordvask-site": dec(branch="master"),
                       "financas-painel": dec(branch="master")},
            excecoes={},
        )
        self.assertEqual(r.violacoes, [])

    def test_branch_nao_observada_vira_violacao(self):
        r = avaliar(
            repos_da_conta={"a": None},
            observado={"a": obs(branch=None)},
            recorte=["a"], declarado={"a": dec()}, excecoes={},
        )
        self.assertIn("nao observad", motivos(r, "branch")[0])

    def test_repo_do_recorte_sem_declaracao_e_violacao_nao_silencio(self):
        """Auditar branch sem saber qual é a de produção seria adivinhação. Quem
        entra no recorte sem declaração vira violação, não passa em branco."""
        r = avaliar(
            repos_da_conta={"repo-novo": "main"},
            observado={"repo-novo": obs()},
            recorte=["repo-novo"], declarado={}, excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["repo-novo"])
        self.assertIn("sem declaracao", r.violacoes[0].motivo)


class GitignoreDeSegredo(unittest.TestCase):
    """Invariante nova #2: repo com função serverless ignora arquivo de segredo.

    Função serverless é onde a credencial mora (Airtable, Twilio, Supabase); o
    modo de falha é um `.env.local` entrar num commit distraído.
    """

    def test_serverless_sem_cobertura_e_violacao(self):
        r = avaliar(
            repos_da_conta={"financas-painel": "master"},
            observado={"financas-painel": obs(branch="master", gitignore=".netlify\n")},
            recorte=["financas-painel"],
            declarado={"financas-painel": dec(branch="master", serverless=True)},
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["financas-painel"])
        self.assertIn(".env", motivos(r, "gitignore")[0])

    def test_cobertura_parcial_ainda_e_violacao(self):
        """`.env` sozinho nao cobre `.env.local` nem `.env.production`, que sao
        exatamente os arquivos que o Netlify CLI e o Vite criam na maquina."""
        r = avaliar(
            repos_da_conta={"automacao-dm": "main"},
            observado={"automacao-dm": obs(gitignore=".env\nnode_modules/\n")},
            recorte=["automacao-dm"], declarado={"automacao-dm": dec()}, excecoes={},
        )
        self.assertIn(".env.*", motivos(r, "gitignore")[0])

    def test_comentario_nao_cobre_nada(self):
        r = avaliar(
            repos_da_conta={"a": "main"},
            observado={"a": obs(gitignore="# .env\n# .env.*\n")},
            recorte=["a"], declarado={"a": dec()}, excecoes={},
        )
        self.assertEqual([v.invariante for v in r.violacoes], ["gitignore"])

    def test_repo_sem_serverless_nao_e_cobrado(self):
        """A invariante nao se aplica onde nao ha credencial rodando; e o relatorio
        diz `n/a` em vez de fingir que passou."""
        r = avaliar(
            repos_da_conta={"kurata-site": "main"},
            observado={"kurata-site": obs(gitignore="node_modules/\n")},
            recorte=["kurata-site"],
            declarado={"kurata-site": dec(serverless=False)},
            excecoes={},
        )
        self.assertEqual(r.violacoes, [])
        self.assertIn("n/a", render(r))

    def test_gitignore_nao_observado_vira_violacao(self):
        r = avaliar(
            repos_da_conta={"a": "main"},
            observado={"a": obs(gitignore=None)},
            recorte=["a"], declarado={"a": dec()}, excecoes={},
        )
        self.assertIn("nao observad", motivos(r, "gitignore")[0])

    def test_repo_sem_gitignore_e_violacao_observada_nao_coleta_falha(self):
        r = avaliar(
            repos_da_conta={"a": "main"},
            observado={"a": obs(gitignore="")},
            recorte=["a"], declarado={"a": dec()}, excecoes={},
        )
        self.assertEqual([v.invariante for v in r.violacoes], ["gitignore"])
        self.assertNotIn("nao observad", motivos(r, "gitignore")[0])


class NaoObservadoNaoEConformidade(unittest.TestCase):
    """O modo de falha que mata auditor: a coleta falha e o verde continua verde."""

    def test_estado_nao_observado_vira_violacao(self):
        r = avaliar(
            repos_da_conta={"nordleads-site": "main"},
            observado={"nordleads-site": obs(alertas=None)},  # gh nao respondeu 204 nem 404
            recorte=["nordleads-site"],
            declarado={"nordleads-site": dec()},
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["nordleads-site"])
        self.assertIn("nao observad", motivos(r, "alertas")[0])

    def test_motivo_separa_desligado_de_nao_observado(self):
        r = avaliar({"a": "main", "b": "main"},
                    {"a": obs(alertas=False), "b": obs(alertas=None)},
                    ["a", "b"], {"a": dec(), "b": dec()}, {})
        self.assertNotEqual(motivos(r, "alertas")[0], motivos(r, "alertas")[1])

    def test_excecao_dispensa_alerta_desligado_mas_nao_cobre_coleta_falha(self):
        r = avaliar({"a": "main"}, {"a": obs(alertas=None)}, ["a"], {"a": dec()},
                    {("a", "alertas"): "repo parado, sem package.json"})
        self.assertEqual(r.dispensados, [])
        self.assertEqual([v.repo for v in r.violacoes], ["a"])

    def test_repo_do_recorte_que_o_gh_nao_devolveu_nao_passa_em_branco(self):
        """Sem entrada em `observado`, tudo e desconhecido — e desconhecido grita."""
        r = avaliar({"a": "main"}, {}, ["a"], {"a": dec()}, {})
        self.assertEqual(sorted(v.invariante for v in r.violacoes),
                         ["alertas", "branch", "gitignore"])


class ExcecaoEPorInvariante(unittest.TestCase):
    """Exceção dispensa UM estado aceito, não abre o repo inteiro."""

    def test_excecao_de_alertas_nao_dispensa_gitignore(self):
        r = avaliar(
            repos_da_conta={"a": "main"},
            observado={"a": obs(alertas=False, gitignore=".netlify\n")},
            recorte=["a"], declarado={"a": dec()},
            excecoes={("a", "alertas"): "motivo escrito"},
        )
        self.assertEqual([v.invariante for v in r.violacoes], ["gitignore"])
        self.assertEqual([d.repo for d in r.dispensados], ["a"])

    def test_repo_pode_violar_duas_invariantes_e_as_duas_aparecem(self):
        """Uma violação não engole a outra: o relatório mostra as duas, com nome."""
        r = avaliar(
            repos_da_conta={"a": "main"},
            observado={"a": obs(branch="main", gitignore=".netlify\n")},
            recorte=["a"], declarado={"a": dec(branch="producao")}, excecoes={},
        )
        self.assertEqual(sorted(v.invariante for v in r.violacoes),
                         ["branch", "gitignore"])


class ContratoDeSaida(unittest.TestCase):
    """Mesmo contrato do check_exposure.py: legível por humano, exit != 0 em violação."""

    def cenario(self):
        return avaliar(
            repos_da_conta={"nordleads-site": "consolidacao", "kurata-site": "main",
                            "ai-job-search": "vitor/perfil-setup"},
            observado={"nordleads-site": obs(branch="consolidacao"),
                       "kurata-site": obs(alertas=False),
                       "ai-job-search": obs(alertas=False)},
            recorte=["nordleads-site", "kurata-site"],
            declarado={"nordleads-site": dec(branch="consolidacao"),
                       "kurata-site": dec()},
            excecoes={},
        )

    def test_saida_lista_todos_os_repos_da_conta_e_marca_o_recorte(self):
        texto = render(self.cenario())
        # repo fora do recorte aparece, mas não condena ninguém
        self.assertIn("ai-job-search", texto)
        self.assertIn("fora do recorte", texto)
        self.assertIn("kurata-site", texto)
        self.assertIn("RESULTADO:", texto)

    def test_saida_mostra_as_tres_invariantes_por_repo(self):
        texto = render(self.cenario())
        self.assertIn("consolidacao", texto)  # branch observada, repo a repo
        for cabecalho in ("alertas", "branch", "gitignore"):
            self.assertIn(cabecalho, texto)

    def test_repo_fora_do_recorte_nao_vira_violacao(self):
        self.assertEqual([v.repo for v in self.cenario().violacoes], ["kurata-site"])

    def test_exit_1_com_violacao_e_0_sem(self):
        self.assertEqual(codigo_saida(self.cenario()), 1)
        limpo = avaliar({"a": "main"}, {"a": obs()}, ["a"], {"a": dec()}, {})
        self.assertEqual(codigo_saida(limpo), 0)


if __name__ == "__main__":
    unittest.main()
