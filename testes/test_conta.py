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


print()
if falhas:
    print(f"FALHOU {len(falhas)}:"); [print("  -", f) for f in falhas]; sys.exit(1)
print("TUDO OK")
