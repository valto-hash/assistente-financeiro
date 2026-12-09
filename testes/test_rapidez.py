"""Testa o que deixou a leitura das notícias e a carteira mais rápidas, e que nada disso muda os resultados:
o panorama não espera as métricas de todos os ativos, o universo baixado em lotes dá as mesmas métricas, e o que fica
guardado no banco volta exatamente igual depois que o servidor reinicia (e, se estiver vencido há pouco, é entregue na
hora enquanto o novo é feito em segundo plano).
Uso: python3 testes/test_rapidez.py"""
import os, sys, tempfile, time, threading
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(APP_TOKEN="")
import mocks, server, armazem  # noqa: E402,F401
sim = server.sim
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

def reiniciar():
    """O que se perde quando o servidor desliga: a memória (cache e históricos baixados)."""
    server.cache.clear(); server._carregados.clear(); server._tentou.clear(); sim._hist.clear()

print("== panorama sem esperar o universo")
chamou = []
orig_univ = server.universo
server.universo = lambda: chamou.append(1) or orig_univ()
t = time.time()
pan = server.panorama(False)
ok(not chamou, "o panorama não chama mais o universo (as métricas de centenas de ativos)")
ok(set(pan["mercado"]) == set(server.REF_PANORAMA), f"os 5 índices de referência aparecem: {sorted(pan['mercado'])}")
ok(pan["atualizado"].endswith("Z"), f"horário com fuso, para a tela mostrar a hora local ({pan['atualizado']})")
ok(all(isinstance(k, str) for k in pan["taxas"]["focus"]["selic"]), "anos do Focus como texto, iguais ao que a tela recebe")
server.universo = orig_univ
univ = server.universo()
iguais = all(pan["mercado"][rot] == {k: univ[cod][k] for k in ("ret_1m", "ret_12m", "vol_aa", "tendencia")}
             for rot, cod in server.REF_PANORAMA.items() if cod in univ)
ibov = sim.metricas_hist("IBOV")
ok(iguais and pan["mercado"]["IBOV"] == {k: ibov[k] for k in ("ret_1m", "ret_12m", "vol_aa", "tendencia")},
   "os números de cada índice são os mesmos de antes (os do universo e o do IBOV)")

print("== universo em lotes = universo de uma vez")
lotes = server.universo()
reiniciar()
mercado = [a for a in server.UNIVERSO if a not in server.RF]
sim.baixar(mercado + sim.BASE)  # como era antes: tudo num download só
de_uma_vez = {a: m for a in mercado if (m := sim.metricas_hist(a))}
ok(server.mesmo_valor(lotes, de_uma_vez), f"mesmas métricas nos {len(de_uma_vez)} ativos, baixando em lotes de {server.BAIXAR_LOTE} ou tudo junto")
ok(len(mercado) > server.BAIXAR_LOTE * 2, "o teste cobre vários lotes")

print("== guardado no banco: volta igual depois de reiniciar")
reiniciar()
contas = []
def lento():
    contas.append(1); return {"a": 1.5, "b": [1, None, "x"], "c": float("nan"), "d": True}
v1 = server.guardado("teste:x", 3600, lento)
reiniciar()
v2 = server.guardado("teste:x", 3600, lento)
ok(len(contas) == 1 and server.mesmo_valor(v1, v2), "depois de reiniciar, o valor vem do banco, igual (inclusive NaN), sem refazer")
reiniciar(); univ2 = server.universo(); pan2 = server.panorama(False)
ok(server.mesmo_valor(univ2, lotes) and not sim._hist, "o universo volta do banco igual e sem baixar nenhum histórico")
ok(server.mesmo_valor(pan2, pan), "o panorama volta do banco igual")
server.guardado("teste:x", 3600, lento)
ok(len(contas) == 1, "lido do banco de novo depois de outro reinício")
server.cache.pop("teste:x")
v3 = server.guardado("teste:x", 3600, lento)
ok(len(contas) == 2,"apagar a chave da memória força o recálculo (o banco é lido uma vez por chave, como os testes esperam)")

print("== vencido há pouco: entrega na hora e refaz em segundo plano")
armazem.gravar("cache_servidor", "teste:y", {"t": time.time() - 5000, "j": '{"versao": 1}'})
reiniciar()
pode = threading.Event(); feito = threading.Event()
def novo():
    pode.wait(5); feito.set(); return {"versao": 2}
t = time.time()
v = server.guardado("teste:y", 3600, novo, velho=12 * 3600)
ok(v == {"versao": 1} and time.time() - t < 1, "a leitura anterior (1h23 vencida, dentro de 12h) volta na hora")
ok(server.guardado("teste:y", 3600, novo, velho=12 * 3600) == {"versao": 1}, "enquanto refaz, quem pede continua recebendo a anterior")
pode.set(); feito.wait(5); time.sleep(0.2)
ok(server.cache["teste:y"][1] == {"versao": 2} and server.guardado("teste:y", 3600, novo, velho=12 * 3600) == {"versao": 2},
   "terminado o segundo plano, a nova vale")
ok(server.mesmo_valor(armazem.ler("cache_servidor", "teste:y")["dados"]["j"], '{"versao": 2}'), "e fica guardada no banco")

armazem.gravar("cache_servidor", "teste:z", {"t": time.time() - 13 * 3600, "j": '{"versao": 1}'})
reiniciar()
ok(server.guardado("teste:z", 3600, lambda: {"versao": 2}, velho=12 * 3600) == {"versao": 2},
   "mais velho que o limite (13h > 12h): espera a nova, não entrega a antiga")

armazem.gravar("cache_servidor", "teste:w", {"t": time.time() - 5000, "j": '{"versao": 1}'})
reiniciar()
def quebra(): raise RuntimeError("fonte fora do ar")
server.guardado("teste:w", 3600, quebra, velho=12 * 3600); time.sleep(0.3)
ok(server.guardado("teste:w", 3600, quebra, velho=12 * 3600) == {"versao": 1}, "se refazer der errado, a anterior continua valendo")
ok("teste:w" not in server._refazendo, "e não fica nada preso em segundo plano")

print("== só guarda o que volta exatamente igual")
reiniciar()
server.guardado("teste:anos", 3600, lambda: {2026: 15.0})
ok(armazem.ler("cache_servidor", "teste:anos") is None, "chave numérica (viraria texto no banco) não é guardada")
server.guardado("teste:ruim", 3600, lambda: {"falhou": True}, ok=lambda v: not v.get("falhou"))
ok(armazem.ler("cache_servidor", "teste:ruim") is None, "resultado com falha (ex.: IA fora do ar) não é guardado")

print("== aquecimento ao ligar")
reiniciar()
os.environ["AQUECER"] = "nao"; server.aquecer(); time.sleep(0.3)
ok("rates" not in server.cache, "AQUECER=nao desliga")
os.environ["AQUECER"] = "sim"; server.aquecer()
for _ in range(100):
    if all(k in server.cache for k in ("rates", "universo", "panorama:r")): break
    time.sleep(0.2)
ok(all(k in server.cache for k in ("rates", "universo", "panorama:r")), "ao ligar, taxas buscadas e o guardado (universo, panorama) já na memória")
ok(server.mesmo_valor(server.cache["universo"][1], lotes) and "IBOV" not in sim._hist, "o universo veio do banco, sem baixar histórico")
time.sleep(0.5)
ok("ref:planos" not in server.cache and "panorama" not in server.cache,
   "nada pesado nem a IA começam sozinhos (quem usa só gastos não fica com o servidor ocupado)")

print("== dois pedidos ao mesmo tempo logo depois de ligar")
reiniciar()
contas.clear()
lento_db = armazem.ler
armazem.ler = lambda col, id_: (time.sleep(0.5), lento_db(col, id_))[1]  # banco acordando (Neon parado)
ths = [threading.Thread(target=lambda: server.guardado("teste:x", 3600, lento)) for _ in range(4)]
for t_ in ths: t_.start()
for t_ in ths: t_.join()
armazem.ler = lento_db
ok(not contas, "quem chega enquanto o banco é lido espera a leitura, não refaz o cálculo")

print("== quanto o app acerta (aba Mercado): guardado no banco")
from fastapi.testclient import TestClient  # noqa: E402
cli = TestClient(server.app)
S = cli.post("/api/conta/cadastrar", json={"nome": "Rapidez", "email": "rapidez@ex.com", "senha": "senhateste1"}).json()
H = {"Authorization": "Bearer " + S["token"]}
reiniciar()
a1 = cli.get("/api/acertos", headers=H).json()
reiniciar()
calc = []
bt, esc = server.acertos.backtest, server.acertos.teste_escolha
server.acertos.backtest = lambda *a, **k: (calc.append("teste"), bt(*a, **k))[1]
server.acertos.teste_escolha = lambda *a, **k: (calc.append("escolha"), esc(*a, **k))[1]
a2 = cli.get("/api/acertos", headers=H).json()
ok(not calc, f"depois de reiniciar, o teste das regras e o da escolha vêm do banco, sem refazer ({calc or 'nada refeito'})")
ok(server.mesmo_valor(a1["teste"], a2["teste"]) and server.mesmo_valor(a1["escolha"], a2["escolha"]), "e a tela recebe exatamente o mesmo")
reiniciar(); server.aquecer()
for _ in range(100):  # as duas chaves são lidas uma depois da outra: espera as duas (com a máquina ocupada, a 2ª demora)
    if server.chave_bt(server.base_teste()) in server.cache and server.chave_escolha() in server.cache: break
    time.sleep(0.2)
ok(server.chave_bt(server.base_teste()) in server.cache and server.chave_escolha() in server.cache, "ao ligar, já vêm do banco para a memória")
ok(server.chave_bt(server.base_teste()) != server.chave_bt(server.base_teste()[1:]), "outra lista de ativos usa outra chave (o guardado não vale para ela)")
server.acertos.backtest, server.acertos.teste_escolha = bt, esc

print("\nTUDO OK" if not falhas else f"\n{len(falhas)} FALHA(S)")
sys.exit(1 if falhas else 0)
