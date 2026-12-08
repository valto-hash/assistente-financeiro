"""Testa a trava do app por PIN (conferida pelo servidor) e a conta compartilhada da casa.
Uso: python3 testes/test_conta.py"""
import os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))
os.environ["DATA_DIR"] = tempfile.mkdtemp()
os.environ.update(APP_TOKEN="")
import mocks, server, usuarios  # noqa: E402,F401
from fastapi.testclient import TestClient  # noqa: E402
c = TestClient(server.app)
falhas = []
def ok(cond, msg):
    print(("  ok   " if cond else "  FALHA ") + msg)
    if not cond: falhas.append(msg)

def conta(nome, email):
    s = c.post("/api/conta/cadastrar", json={"nome": nome, "email": email, "senha": "senhateste1"}).json()
    return {"Authorization": "Bearer " + s["token"]}, s["usuario"]["id"]

def nova_sessao(email):
    s = c.post("/api/conta/entrar", json={"email": email, "senha": "senhateste1"}).json()
    return {"Authorization": "Bearer " + s["token"]}

print("== PIN do app")
H, uid = conta("Ana", "ana@ex.com")
ok(c.get("/api/conta/eu", headers=H).json()["pin"] is False, "conta nova sem PIN")
for fraco, motivo in (("12", "curto"), ("abcd", "letras"), ("1111", "repetido"), ("1234", "sequência"), ("9876", "sequência ao contrário"), ("123456789", "longo")):
    ok(c.put("/api/conta/pin", headers=H, json={"pin": fraco}).status_code == 400, f"PIN {motivo} recusado")
ok(c.put("/api/conta/pin", headers=H, json={"pin": "2580", "minutos": 7}).status_code == 400, "tempo fora das opções recusado")
r = c.put("/api/conta/pin", headers=H, json={"pin": "2580", "minutos": 15})
ok(r.status_code == 200 and r.json()["pin"] is True and r.json()["pin_minutos"] == 15, "PIN ligado com 15 minutos")
ok("2580" not in str(usuarios.armazem.ler("usuario", uid)), "o PIN fica guardado só como hash")

ok(c.post("/api/conta/travar", headers=H).json()["travada"] is True, "trava a sessão")
ok(c.post("/api/conta/travar", headers=H).json()["travada"] is True, "travar de novo não dá erro")
for rota in ("/api/gastos", "/api/contas", "/api/carteira", "/api/conta/eu", "/api/irpf"):
    ok(c.get(rota, headers=H).status_code == 423, f"travado: {rota} responde 423 (sem dados)")
ok(c.delete("/api/conta/pin", headers=H).status_code == 423, "travado não dá para desligar o PIN")
ok(c.put("/api/conta/pin", headers=H, json={"pin": "1357"}).status_code == 423, "travado não dá para trocar o PIN")
H2 = nova_sessao("ana@ex.com")
ok(c.get("/api/gastos", headers=H2).status_code == 200, "a trava é por aparelho: outra sessão continua aberta")

r = c.post("/api/conta/destravar", headers=H, json={"pin": "0000"})
ok(r.status_code == 400 and "4 tentativas" in r.json()["detail"], f"PIN errado conta as tentativas: {r.json()['detail']}")
ok(c.get("/api/gastos", headers=H).status_code == 423, "PIN errado continua travado")
r = c.post("/api/conta/destravar", headers=H, json={"pin": "2580"})
ok(r.status_code == 200 and c.get("/api/gastos", headers=H).status_code == 200, "PIN certo destrava")
ok(usuarios.armazem.ler("sessao", usuarios._hash_token(H["Authorization"][7:]))["dados"].get("erros_pin") is None,
   "PIN certo zera os erros")

c.post("/api/conta/travar", headers=H)
for i in range(4):
    r = c.post("/api/conta/destravar", headers=H, json={"pin": "0000"})
ok(r.status_code == 400 and "1 tentativa " in r.json()["detail"], f"no quarto erro avisa que falta uma: {r.json()['detail']}")
r = c.post("/api/conta/destravar", headers=H, json={"pin": "0000"})
ok(r.status_code == 401 and "senha" in r.json()["detail"], "5 PINs errados encerram a sessão")
ok(c.get("/api/gastos", headers=H).status_code == 401, "sessão encerrada não volta nem com o PIN certo")
ok(c.post("/api/conta/destravar", headers=H, json={"pin": "2580"}).status_code == 401, "destravar sessão encerrada: 401")


H3 = nova_sessao("ana@ex.com")
c.post("/api/conta/travar", headers=H3)
ok(c.post("/api/conta/sair", headers=H3).status_code == 200, "sair funciona com o app travado")
ok(c.get("/api/gastos", headers=H3).status_code == 401, "depois de sair a sessão acabou")
ok(c.post("/api/conta/travar", headers=H3).status_code == 401, "travar sem sessão: 401")

r = c.delete("/api/conta/pin", headers=H2)
ok(r.status_code == 200 and r.json()["pin"] is False, "desliga o PIN")
ok(c.post("/api/conta/travar", headers=H2).json()["travada"] is False, "sem PIN o app não trava")
ok(c.get("/api/gastos", headers=H2).status_code == 200, "sem PIN os dados seguem abertos")
c.put("/api/conta/pin", headers=H2, json={"pin": "2580"})
c.post("/api/conta/travar", headers=H2)
usuarios.remover_pin(uid)
ok(c.get("/api/gastos", headers=H2).status_code == 200, "sessão travada fica livre se o PIN deixar de existir")


print("== conta compartilhada da casa")
import casa  # noqa: E402
A, ua = conta("Bia Souza", "bia@ex.com")
B, ub = conta("Caio Lima", "caio@ex.com")
X, ux = conta("Estranho", "x@ex.com")
c.post("/api/gastos", headers=B, json=[{"data": "2026-11-03", "descricao": "Gasto antigo do Caio", "valor": -77}])
c.post("/api/gastos", headers=A, json=[{"data": "2026-11-05", "descricao": "Mercado da casa", "valor": -250}])
c.put("/api/financas", headers=A, json={"renda_mensal": 9000, "reserva_meses": 6})
c.post("/api/contas", headers=A, json=[{"nome": "Aluguel", "categoria": "Moradia", "valor": 2000, "dia": 10}])
ok(c.get("/api/casa", headers=A).json()["ativa"] is False, "sem casa compartilhada no começo")
cv = c.post("/api/casa/convite", headers=A).json()
ok(len(cv["codigo"]) == 9 and cv["codigo"][4] == "-" and cv["convite_expira"], f"convite com código de 8 letras: {cv['codigo']}")
ok(cv["codigo"].replace("-", "") not in str(usuarios.armazem.listar("casa_convite")), "o código fica guardado só como hash")
cv2 = c.post("/api/casa/convite", headers=A).json()
ok(c.post("/api/casa/entrar", headers=B, json={"codigo": cv["codigo"]}).status_code == 400, "código antigo deixa de valer ao gerar outro")
ok(c.post("/api/casa/entrar", headers=A, json={"codigo": cv2["codigo"]}).status_code == 400, "não dá para entrar na própria casa")
r = c.post("/api/casa/entrar", headers=B, json={"codigo": cv2["codigo"].lower().replace("-", " ")})
ok(r.status_code == 200 and r.json()["ativa"] and not r.json()["sou_dona"], "entra com o código (sem diferença de maiúsculas e traço)")
ok([p["nome"] for p in r.json()["pessoas"]] == ["Bia Souza", "Caio Lima"] and "email" not in str(r.json()), "mostra só os nomes de quem está na casa")
ok(c.post("/api/casa/entrar", headers=X, json={"codigo": cv2["codigo"]}).status_code == 400, "o código é de uso único")
ok(c.get("/api/conta/eu", headers=B).json()["casa"] is True and c.get("/api/conta/eu", headers=X).json()["casa"] is False, "conta mostra se está numa casa")

g = c.get("/api/gastos?mes=2026-11", headers=B).json()
descs = [i["descricao"] for i in g["itens"]]
ok("Mercado da casa" in descs and "Gasto antigo do Caio" not in descs, "quem entra vê os gastos da casa (os antigos dele ficam guardados)")
c.post("/api/gastos", headers=B, json=[{"data": "2026-11-06", "descricao": "Farmácia", "valor": -40}])
itA = {i["descricao"]: i for i in c.get("/api/gastos?mes=2026-11", headers=A).json()["itens"]}
ok("Farmácia" in itA and itA["Farmácia"].get("por") == "Caio", "a dona vê o gasto lançado por ele, com o nome de quem lançou")
r = c.post("/api/gastos/rapido", headers=A, json={"texto": "gastei 30 na padaria"}).json()
ok(r["criados"] and r["criados"][0].get("por") == "Bia", "lançamento por frase também marca quem lançou")
ok(c.get("/api/financas", headers=B).json()["renda_mensal"] == 9000, "renda e reserva são da casa")
ok([i["nome"] for i in c.get("/api/contas", headers=B).json()["itens"]] == ["Aluguel"], "contas do mês são da casa")
cid = c.get("/api/contas", headers=B).json()["itens"][0]["id"]
ok(c.post(f"/api/contas/{cid}/pagar", headers=B, json={"mes": "2026-12", "pago": True}).status_code == 200
   and c.get("/api/contas", headers=A).json()["itens"][0]["pagamentos"].get("2026-12"), "quem paga marca e a outra pessoa vê")
ok(c.post("/api/cartoes", headers=B, json={"nome": "Nubank", "fecha": 3, "vence": 10}).status_code == 200
   and [k["nome"] for k in c.get("/api/cartoes", headers=A).json()["cartoes"]] == ["Nubank"], "cartões são da casa")
c.put("/api/dividas", headers=A, json={"itens": [{"nome": "Financiamento", "saldo": 10000, "juros_mes": 1.5, "parcela": 500}]})
ok([d["nome"] for d in c.get("/api/dividas", headers=B).json()["itens"]] == ["Financiamento"], "dívidas são da casa")
ok(c.get("/api/previsao", headers=B).status_code == 200, "previsão do saldo funciona para quem entrou")
c.post("/api/irpf/mensal", headers=A, json={"bruto": 6000})
ok(c.get("/api/irpf", headers=A).json()["mensal"].get("bruto") == 6000 and c.get("/api/irpf", headers=B).json()["mensal"].get("bruto") in (None, 0, ""),
   "imposto de renda continua de cada pessoa")
ok(c.post("/api/casa/convite", headers=B).status_code == 400, "só a dona convida")
ok(c.delete(f"/api/casa/pessoas/{ua}", headers=B).status_code == 404, "quem entrou não remove ninguém")
cvx = c.post("/api/casa/convite", headers=X).json()["codigo"]
r = c.post("/api/casa/entrar", headers=B, json={"codigo": cvx})
ok(r.status_code == 400 and "Saia" in r.json()["detail"], "quem já está numa casa não entra em outra")
c.delete("/api/casa/convite", headers=X)
ok(c.post("/api/casa/entrar", headers=B, json={"codigo": cvx}).status_code == 400 and c.get("/api/casa", headers=X).json()["convite_expira"] is None, "convite cancelado deixa de valer")

r = c.post("/api/casa/sair", headers=B)
ok(r.status_code == 200 and r.json()["ativa"] is False, "sai da casa")
descs = [i["descricao"] for i in c.get("/api/gastos?mes=2026-11", headers=B).json()["itens"]]
ok(descs == ["Gasto antigo do Caio"], f"ao sair, voltam os gastos dele: {descs}")
ok(c.get("/api/financas", headers=B).json()["renda_mensal"] == 0, "e o orçamento dele")
ok("Farmácia" in [i["descricao"] for i in c.get("/api/gastos?mes=2026-11", headers=A).json()["itens"]], "o que ele lançou na casa fica na casa")
ok(c.get("/api/casa", headers=A).json()["ativa"] is False, "casa sem ninguém volta a ser só da dona")
ok(c.post("/api/casa/sair", headers=A).status_code == 400, "a dona não 'sai' da própria casa")

cv = c.post("/api/casa/convite", headers=A).json()
c.post("/api/casa/entrar", headers=B, json={"codigo": cv["codigo"]})
r = c.delete(f"/api/casa/pessoas/{ub}", headers=A)
ok(r.status_code == 200 and r.json()["ativa"] is False and casa.dono(ub) == ub, "a dona remove alguém da casa")
ok(c.delete(f"/api/casa/pessoas/{ux}", headers=A).status_code == 404, "remover quem não está na casa: 404")

for i in range(9):
    c.post("/api/casa/entrar", headers=X, json={"codigo": f"ERRA-{i:04d}"})
ok(c.post("/api/casa/entrar", headers=X, json={"codigo": "ERRA-9999"}).status_code == 429, "códigos errados demais seguidos: espera 1 hora")
server.fails.clear()

print("== apagar conta com casa")
cv = c.post("/api/casa/convite", headers=A).json()
c.post("/api/casa/entrar", headers=B, json={"codigo": cv["codigo"]})
cv = c.post("/api/casa/convite", headers=A).json()
c.post("/api/casa/entrar", headers=X, json={"codigo": cv["codigo"]})
ok(len(c.get("/api/casa", headers=X).json()["pessoas"]) == 3, "casa com três pessoas")
ok(c.request("DELETE", "/api/conta", headers=A, json={"email": "bia@ex.com", "senha": "senhateste1"}).status_code == 200, "a dona apaga a conta")
r = c.get("/api/casa", headers=B).json()
ok(r["sou_dona"] and [p["nome"] for p in r["pessoas"]] == ["Caio Lima", "Estranho"], "a casa passa para quem entrou primeiro")
ok("Mercado da casa" in [i["descricao"] for i in c.get("/api/gastos?mes=2026-11", headers=X).json()["itens"]], "com os dados da casa")
ok(c.get("/api/financas", headers=X).json()["renda_mensal"] == 9000, "orçamento da casa preservado")
ok(not usuarios.armazem.ler("casa", ua) and not usuarios.armazem.ler("gastos", ua), "nada fica na conta apagada")
ok(c.request("DELETE", "/api/conta", headers=X, json={"email": "x@ex.com", "senha": "senhateste1"}).status_code == 200, "quem entrou apaga a conta")
r = c.get("/api/casa", headers=B).json()
ok(r["ativa"] is False and not usuarios.armazem.ler("casa_de", ux), "e sai da casa")
ok("Mercado da casa" in [i["descricao"] for i in c.get("/api/gastos?mes=2026-11", headers=B).json()["itens"]], "os dados da casa ficam com quem continua")

print()
if falhas:
    print(f"FALHOU {len(falhas)}:"); [print("  -", f) for f in falhas]; sys.exit(1)
print("TUDO OK")
