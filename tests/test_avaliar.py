"""Testes da decisão do auditor de repos (ticket nordleads-site#4).

O seam é `avaliar()`: função pura que recebe o estado JÁ OBSERVADO e devolve o
veredito. A coleta via `gh` não é testada aqui de propósito — é I/O, e quem prova
que ela funciona é o teste negativo de ponta a ponta exigido pelo ticket.
"""
import sys, os, unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from audit_repos import avaliar, render, codigo_saida


class AlertaDeDependencia(unittest.TestCase):

    def test_recorte_que_cita_repo_inexistente_grita(self):
        """O modo de falha que faria o auditor mentir verde: o recorte envelhece,
        o repo foi renomeado ou apagado, e ninguém observa nada sobre ele. Isso é
        violação do auditor, não silêncio."""
        r = avaliar(
            repos_da_conta=["nordleads-site"],
            observado={"nordleads-site": True},
            recorte=["nordleads-site", "repo-que-nao-existe-mais"],
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["repo-que-nao-existe-mais"])
        self.assertIn("nao existe na conta", r.violacoes[0].motivo)

    def test_excecao_declarada_dispensa_o_repo_mas_aparece_com_motivo(self):
        """Exceção nunca some em silêncio: ela sai do balde de violação e entra
        num balde visível, carregando o motivo escrito."""
        r = avaliar(
            repos_da_conta=["nordvask-site"],
            observado={"nordvask-site": False},
            recorte=["nordvask-site"],
            excecoes={"nordvask-site": "sem package.json, Dependabot e no-op hoje"},
        )
        self.assertEqual(r.violacoes, [])
        self.assertEqual(
            [(d.repo, d.motivo) for d in r.dispensados],
            [("nordvask-site", "sem package.json, Dependabot e no-op hoje")],
        )

    def test_repo_do_recorte_sem_alerta_e_violacao_nomeada(self):
        r = avaliar(
            repos_da_conta=["nordleads-site", "kurata-site"],
            observado={"nordleads-site": True, "kurata-site": False},
            recorte=["nordleads-site", "kurata-site"],
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["kurata-site"])


class NaoObservadoNaoEConformidade(unittest.TestCase):
    """O modo de falha que mata auditor: a coleta falha e o verde continua verde."""

    def test_estado_nao_observado_vira_violacao(self):
        r = avaliar(
            repos_da_conta=["nordleads-site"],
            observado={"nordleads-site": None},   # gh nao respondeu 204 nem 404
            recorte=["nordleads-site"],
            excecoes={},
        )
        self.assertEqual([v.repo for v in r.violacoes], ["nordleads-site"])
        self.assertIn("nao observado", r.violacoes[0].motivo)

    def test_motivo_separa_desligado_de_nao_observado(self):
        r = avaliar(["a", "b"], {"a": False, "b": None}, ["a", "b"], {})
        self.assertNotEqual(r.violacoes[0].motivo, r.violacoes[1].motivo)

    def test_excecao_dispensa_alerta_desligado_mas_nao_cobre_coleta_falha(self):
        r = avaliar(["a"], {"a": None}, ["a"], {"a": "repo parado, sem package.json"})
        self.assertEqual(r.dispensados, [])
        self.assertEqual([v.repo for v in r.violacoes], ["a"])


class ContratoDeSaida(unittest.TestCase):
    """Mesmo contrato do check_exposure.py: legível por humano, exit != 0 em violação."""

    def cenario(self):
        return avaliar(
            repos_da_conta=["nordleads-site", "kurata-site", "ai-job-search"],
            observado={"nordleads-site": True, "kurata-site": False,
                       "ai-job-search": False},
            recorte=["nordleads-site", "kurata-site"],
            excecoes={},
        )

    def test_saida_lista_todos_os_repos_da_conta_e_marca_o_recorte(self):
        texto = render(self.cenario())
        # repo fora do recorte aparece, mas não condena ninguém
        self.assertIn("ai-job-search", texto)
        self.assertIn("fora do recorte", texto)
        self.assertIn("kurata-site", texto)
        self.assertIn("RESULTADO:", texto)

    def test_repo_fora_do_recorte_nao_vira_violacao(self):
        self.assertEqual([v.repo for v in self.cenario().violacoes], ["kurata-site"])

    def test_exit_1_com_violacao_e_0_sem(self):
        self.assertEqual(codigo_saida(self.cenario()), 1)
        limpo = avaliar(["a"], {"a": True}, ["a"], {})
        self.assertEqual(codigo_saida(limpo), 0)


if __name__ == "__main__":
    unittest.main()
