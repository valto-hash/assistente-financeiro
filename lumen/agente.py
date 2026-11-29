"""O ciclo de pensamento do Lumen: conversa com o modelo, usa ferramentas quando ele pede e repete até ter a resposta."""
import json
import re

import ferramentas as fer
from motor import MotorErro, SemFerramentas

LIMITE_ARQUIVO = 40_000  # caracteres de cada arquivo de texto anexado
CONTEXTO_MIN, CONTEXTO_MAX = 8192, 32768


def converter_historico(mensagens_db: list[dict]) -> list[dict]:
    """Mensagens do banco -> formato interno do motor (imagens em base64, arquivos de texto dentro da mensagem)."""
    saida = []
    for m in mensagens_db:
        if m["papel"] not in ("user", "assistant"):
            continue
        conteudo = m.get("conteudo") or ""
        imagens = []
        for a in m.get("anexos") or []:
            if a.get("tipo") == "imagem" and a.get("dados"):
                imagens.append(a["dados"])
            elif a.get("tipo") == "texto" and a.get("texto"):
                t = a["texto"]
                if len(t) > LIMITE_ARQUIVO:
                    t = t[:LIMITE_ARQUIVO] + "\n[... arquivo cortado por ser longo]"
                conteudo += f"\n\n[Arquivo anexado: {a.get('nome', 'arquivo')}]\n```\n{t}\n```"
        d = {"papel": m["papel"], "conteudo": conteudo}
        if imagens:
            d["imagens"] = imagens
        saida.append(d)
    return saida


def recortar(msgs: list[dict], limite_chars: int = 90_000) -> list[dict]:
    """Mantém a mensagem de sistema e as mais recentes que couberem. A última mensagem sempre fica."""
    if not msgs:
        return msgs
    sistema = [m for m in msgs[:1] if m["papel"] == "system"]
    resto = msgs[len(sistema):]
    total = sum(len(m.get("conteudo") or "") for m in sistema)
    escolhidas = []
    for m in reversed(resto):
        tam = len(m.get("conteudo") or "") + 1500 * len(m.get("imagens") or [])
        if escolhidas and total + tam > limite_chars:
            break
        escolhidas.append(m)
        total += tam
    escolhidas.reverse()
    while escolhidas and escolhidas[0]["papel"] != "user" and len(escolhidas) > 1:
        escolhidas.pop(0)
    return sistema + escolhidas


def tamanho_contexto(msgs: list[dict]) -> int:
    chars = sum(len(m.get("conteudo") or "") for m in msgs)
    tokens = int(chars / 3.2) + 2500  # folga para a resposta
    ctx = CONTEXTO_MIN
    while ctx < tokens and ctx < CONTEXTO_MAX:
        ctx *= 2
    return ctx


_CHAMADA_EM_TEXTO = re.compile(r"^\s*(?:<tool_call>\s*)?(\{.*\})\s*(?:</tool_call>)?\s*$", re.S)


def chamada_escrita_como_texto(texto: str, nomes: set[str]) -> list[dict]:
    """Modelos pequenos às vezes escrevem a chamada de ferramenta como texto em vez de usar o formato certo."""
    m = _CHAMADA_EM_TEXTO.match(texto or "")
    if not m:
        return []
    try:
        d = json.loads(m.group(1))
    except ValueError:
        return []
    nome = d.get("name") or d.get("nome")
    args = d.get("arguments") or d.get("parameters") or d.get("argumentos") or {}
    if nome in nomes and isinstance(args, dict):
        return [{"id": "t0", "nome": nome, "argumentos": args}]
    return []


async def responder(motor, modelo: str, msgs: list[dict], definicoes: list[dict], executor,
                    temperatura: float = 0.6, pensar: bool = True, sistema_sem_ferramentas: str | None = None,
                    max_rodadas: int = 6):
    """Gera eventos para a tela: texto, pensamento, ferramenta, resultado, aviso, desfazer_texto."""
    msgs = list(msgs)
    usar = bool(definicoes)
    nomes = {d["function"]["name"] for d in definicoes}
    for rodada in range(max_rodadas + 1):
        ultima = rodada == max_rodadas
        texto, chamadas = "", []
        try:
            async for ev in motor.conversar(msgs, modelo, ferramentas=definicoes if usar and not ultima else None,
                                            temperatura=temperatura, pensar=pensar, contexto=tamanho_contexto(msgs)):
                if ev["tipo"] == "texto":
                    texto += ev["texto"]
                    yield ev
                elif ev["tipo"] == "pensamento":
                    yield ev
                elif ev["tipo"] == "chamadas":
                    chamadas += ev["chamadas"]
        except SemFerramentas:
            if not usar:
                raise MotorErro("O modelo recusou o pedido.")
            usar = False
            if sistema_sem_ferramentas and msgs and msgs[0]["papel"] == "system":
                msgs[0] = {"papel": "system", "conteudo": sistema_sem_ferramentas}
            yield {"tipo": "aviso", "texto": f"O modelo {modelo} não sabe usar ferramentas (busca na web, contas...). "
                                             "Respondendo só com o que ele já sabe. Para ferramentas, use qwen3 ou llama3.1."}
            continue
        if not chamadas and usar and not ultima:
            chamadas = chamada_escrita_como_texto(texto, nomes)
            if chamadas:
                yield {"tipo": "desfazer_texto", "tamanho": len(texto)}
                texto = ""
        if not chamadas or ultima:
            return
        msgs.append({"papel": "assistant", "conteudo": texto, "chamadas": chamadas})
        for c in chamadas:
            yield {"tipo": "ferramenta", "id": c["id"], "nome": c["nome"], "argumentos": c["argumentos"],
                   "resumo": fer.resumo_chamada(c["nome"], c["argumentos"])}
            resultado = await executor.rodar(c["nome"], c["argumentos"])
            yield {"tipo": "resultado", "id": c["id"], "resultado": resultado[:4000]}
            msgs.append({"papel": "tool", "conteudo": resultado, "nome_ferramenta": c["nome"], "id_chamada": c["id"]})
        if texto:
            yield {"tipo": "texto", "texto": "\n\n"}
