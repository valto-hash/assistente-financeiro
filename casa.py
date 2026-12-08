"""Conta compartilhada da casa: duas ou mais pessoas veem e lançam nos mesmos gastos, cartões, contas do mês, orçamento,
dívidas e saldo conferido com o banco. Investimentos, imposto de renda, empresa, assinatura e PIN continuam de cada pessoa.

Os dados da casa ficam na conta de quem criou a casa (a dona). Quem entra não perde nada: os próprios lançamentos ficam
guardados, sem aparecer, e voltam se a pessoa sair da casa. O convite é um código de uso único que vence em 48 horas;
só o hash dele fica guardado."""
import hashlib, secrets, time
import armazem

COMPARTILHADO = ("gastos", "contas", "financas", "dividas", "saldo_conta")  # coleções que passam a ser da casa
O_QUE = "gastos, cartões, contas do mês, renda e reserva, dívidas e o saldo conferido com o banco"
MAX_PESSOAS = 6  # a dona e mais cinco
CONVITE_HORAS = 48
LETRAS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O e 1/I, que se confundem ao ditar


def dono(uid):
    """De quem são os dados de organização desta pessoa: da dona da casa, se ela entrou numa; senão, dela mesma."""
    d = armazem.ler("casa_de", uid)
    return d["dados"]["dono"] if d else uid


def _casa(dono_uid):
    d = armazem.ler("casa", dono_uid)
    return {"membros": [], **(d["dados"] if d else {})}


def _hash(codigo):
    limpo = "".join(ch for ch in str(codigo or "").upper() if ch.isalnum())
    return hashlib.sha256(("casa:" + limpo).encode()).hexdigest()


def _gravar(dono_uid, c):
    if c.get("membros") or c.get("convite"):
        armazem.gravar("casa", dono_uid, c)
    else:
        armazem.apagar("casa", dono_uid)


def convidar(uid):
    """Gera um código novo (o anterior deixa de valer)."""
    if armazem.ler("casa_de", uid):
        raise ValueError("Você está na casa de outra pessoa: só quem criou a casa pode convidar.")
    c = _casa(uid)
    if len(c["membros"]) + 1 >= MAX_PESSOAS:
        raise ValueError(f"A casa já tem {MAX_PESSOAS} pessoas, o máximo.")
    if c.get("convite"):
        armazem.apagar("casa_convite", c["convite"]["hash"])
    cod = "".join(secrets.choice(LETRAS) for _ in range(8))
    h, expira = _hash(cod), time.time() + CONVITE_HORAS * 3600
    armazem.gravar("casa_convite", h, {"dono": uid, "expira": expira})
    _gravar(uid, {**c, "convite": {"hash": h, "expira": expira}})
    return {"codigo": f"{cod[:4]}-{cod[4:]}", "expira": expira}


def cancelar_convite(uid):
    c = _casa(uid)
    if c.get("convite"):
        armazem.apagar("casa_convite", c.pop("convite")["hash"])
        _gravar(uid, c)


def entrar(uid, codigo):
    """Entra na casa de quem gerou o código. PermissionError: código errado ou vencido (conta como tentativa)."""
    h = _hash(codigo)
    cv = armazem.ler("casa_convite", h)
    if not cv or cv["dados"]["expira"] < time.time() or not armazem.ler("usuario", cv["dados"]["dono"]):
        raise PermissionError("Código errado ou vencido. Peça um código novo a quem criou a casa.")
    d = cv["dados"]["dono"]
    if d == uid:
        raise ValueError("Este código é da sua casa: mande para a pessoa que você quer convidar.")
    if armazem.ler("casa_de", uid):
        raise ValueError("Você já está numa casa. Saia dela antes de entrar em outra.")
    proprio = _casa(uid)
    if proprio["membros"]:
        raise ValueError("Há pessoas na sua casa. Remova-as antes de entrar na casa de outra pessoa.")
    c = _casa(d)
    if len(c["membros"]) + 1 >= MAX_PESSOAS:
        raise ValueError(f"A casa já tem {MAX_PESSOAS} pessoas, o máximo.")
    agora = time.time()
    armazem.apagar("casa_convite", h)
    c.pop("convite", None)
    _gravar(d, {**c, "membros": c["membros"] + [{"uid": uid, "desde": agora}]})
    armazem.gravar("casa_de", uid, {"dono": d, "desde": agora})
    if proprio.get("convite"):  # o convite da casa (vazia) de quem entrou deixa de valer
        cancelar_convite(uid)
    return d


def _tirar(dono_uid, membro_uid):
    c = _casa(dono_uid)
    if not any(m["uid"] == membro_uid for m in c["membros"]):
        raise KeyError(membro_uid)
    armazem.apagar("casa_de", membro_uid)
    _gravar(dono_uid, {**c, "membros": [m for m in c["membros"] if m["uid"] != membro_uid]})


def sair(uid):
    d = armazem.ler("casa_de", uid)
    if not d:
        raise ValueError("Você não está na casa de outra pessoa.")
    _tirar(d["dados"]["dono"], uid)


def remover(dono_uid, membro_uid):
    """A dona tira alguém da casa; a pessoa volta aos próprios dados."""
    _tirar(dono_uid, membro_uid)


def ao_excluir(uid):
    """Antes de apagar uma conta. Quem entrou numa casa sai dela. Se a dona apagar a conta com gente na casa, a casa e os
    dados dela passam para quem entrou primeiro (no lugar dos lançamentos antigos guardados dessa pessoa)."""
    if armazem.ler("casa_de", uid):
        sair(uid)
        return
    c = _casa(uid)
    if c.get("convite"):
        armazem.apagar("casa_convite", c["convite"]["hash"])
    if c["membros"]:
        nova, resto = c["membros"][0]["uid"], c["membros"][1:]
        for col in COMPARTILHADO:
            x = armazem.ler(col, uid)
            if x: armazem.gravar(col, nova, x["dados"])
            else: armazem.apagar(col, nova)
        armazem.apagar("casa_de", nova)
        for m in resto:
            armazem.gravar("casa_de", m["uid"], {"dono": nova, "desde": m["desde"]})
        _gravar(nova, {"membros": resto})
    armazem.apagar("casa", uid)


def autor(uid):
    """Primeiro nome de quem lança, se a pessoa divide a casa com alguém (a lista mostra quem lançou cada gasto)."""
    d = dono(uid)
    if d == uid and not _casa(uid)["membros"]:
        return None
    nome = (((armazem.ler("usuario", uid) or {}).get("dados") or {}).get("nome") or "").split()
    return nome[0][:30] if nome else "Alguém"


def resumo(uid):
    """O que a tela mostra: quem está na casa (só o nome), se a pessoa é a dona e se há convite valendo."""
    d = dono(uid)
    c = _casa(d)
    nome = lambda u: (((armazem.ler("usuario", u) or {}).get("dados") or {}).get("nome") or "Sem nome")
    pessoas = [{"id": d, "nome": nome(d), "dona": True}] + [{"id": m["uid"], "nome": nome(m["uid"]), "dona": False} for m in c["membros"]]
    cv = c.get("convite") if d == uid else None
    return {"ativa": len(pessoas) > 1, "sou_dona": d == uid, "pessoas": pessoas if len(pessoas) > 1 else [],
            "convite_expira": cv["expira"] if cv and cv["expira"] > time.time() else None,
            "max": MAX_PESSOAS, "o_que": O_QUE}
