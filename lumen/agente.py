"""O ciclo de pensamento do Lumen: conversa com o modelo, usa ferramentas quando ele pede e repete até ter a resposta.

Dois jeitos de usar ferramentas:
- nativo: o modelo sabe chamar ferramentas (qwen3, llama3.1...). Mais confiável.
- por texto: para modelos sem esse suporte, ensinamos um formato <ferramenta>{...}</ferramenta> no próprio texto.
  Assim QUALQUER modelo consegue pesquisar, calcular, lembrar e cuidar do computador.
"""
import asyncio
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
        if m["papel"] == "assistant" and m.get("ferramentas"):
            usadas = "; ".join(f.get("resumo", f.get("nome", "")) for f in m["ferramentas"])[:600]
            conteudo = f"(ferramentas usadas nesta resposta: {usadas})\n{conteudo}"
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


# ---------------- ferramentas por texto ----------------
_BLOCO = re.compile(r"<ferramenta>\s*(\{.*?\})\s*</ferramenta>", re.S)
_TAG_COM_NOME = re.compile(r"<(\w+)>\s*(\{.*?\})\s*(?:</\1>|>|$)", re.S)
_CHAMADA_EM_TEXTO = re.compile(r"^\s*(?:<tool_call>\s*)?(\{.*\})\s*(?:</tool_call>)?\s*$", re.S)


def instrucoes_por_texto(definicoes: list[dict]) -> str:
    linhas = []
    for d in definicoes:
        f = d["function"]
        props = f["parameters"].get("properties", {})
        args = ", ".join(f'"{k}": {v.get("type", "string")}' for k, v in props.items())
        linhas.append(f"- {f['name']}({{{args}}}): {f['description']}")
    return (
        "\n\nFERRAMENTAS (como usar): para usar uma ferramenta, responda APENAS com um bloco assim, sem mais nada:\n"
        '<ferramenta>{"nome": "nome_da_ferramenta", "argumentos": {"chave": "valor"}}</ferramenta>\n'
        "Você receberá o resultado em seguida e então poderá responder ou usar outra ferramenta. "
        "Quando já tiver o que precisa, responda normalmente, sem bloco.\n" + "\n".join(linhas)
    )


SINONIMOS = {
    "pesquisar_arquivos": "procurar_arquivos", "buscar_arquivos": "procurar_arquivos", "procurar_arquivo": "procurar_arquivos",
    "encontrar_arquivo": "procurar_arquivos", "listar_arquivos": "listar_pasta", "listar_diretorio": "listar_pasta",
    "abrir_arquivo": "ler_arquivo", "ler": "ler_arquivo", "pesquisar": "buscar_na_web", "pesquisar_web": "buscar_na_web",
    "buscar_web": "buscar_na_web", "busca_web": "buscar_na_web", "web_search": "buscar_na_web", "search": "buscar_na_web",
    "calculadora": "calcular", "calculo": "calcular", "calculate": "calcular", "data_hora": "data_e_hora",
    "hora_atual": "data_e_hora", "lembrete": "criar_lembrete", "agendar": "criar_lembrete", "lembrar": "salvar_memoria",
}


def nome_valido(nome: str, nomes: set[str]) -> str | None:
    """Acerta nomes inventados por modelos pequenos. Ações que mudam algo nunca são adivinhadas."""
    if nome in nomes:
        return nome
    alvo = SINONIMOS.get((nome or "").lower())
    if alvo in nomes:
        return alvo
    import difflib

    seguras = [n for n in nomes if n not in fer.PEDEM_APROVACAO]
    parecido = difflib.get_close_matches((nome or "").lower(), seguras, n=1, cutoff=0.75)
    return parecido[0] if parecido else None


def _reparar(bruto: str, nomes: set[str]) -> dict | None:
    """Modelos pequenos erram o JSON (ex.: esquecem "argumentos"). Recupera o nome e o primeiro objeto de argumentos."""
    m = re.search(r'"(?:nome|name)"\s*:\s*"(\w+)"', bruto)
    if not m or not nome_valido(m.group(1), nomes):
        return None
    args = {}
    a = re.search(r"\{[^{}]*\}", bruto[m.end():])
    if a:
        try:
            args = json.loads(a.group(0))
        except ValueError:
            args = {}
    return {"nome": nome_valido(m.group(1), nomes), "argumentos": args if isinstance(args, dict) else {}}


def _json_chamada(bruto: str, nomes: set[str]) -> dict | None:
    try:
        d = json.loads(bruto)
    except ValueError:
        return _reparar(bruto, nomes)
    if not isinstance(d, dict):
        return None
    nome = nome_valido(d.get("nome") or d.get("name") or "", nomes)
    args = d.get("argumentos") or d.get("arguments") or d.get("parameters") or {}
    if nome and isinstance(args, dict):
        return {"nome": nome, "argumentos": args}
    return None


def chamadas_no_texto(texto: str, nomes: set[str]) -> tuple[list[dict], int]:
    """Acha chamadas escritas como texto. Devolve (chamadas, posição onde começa o trecho a apagar da tela)."""
    chamadas, inicio = [], None
    for i, m in enumerate(_BLOCO.finditer(texto or "")):
        c = _json_chamada(m.group(1), nomes)
        if c:
            c["id"] = f"t{i}"
            chamadas.append(c)
            inicio = m.start() if inicio is None else inicio
    if chamadas:
        return chamadas, inicio
    for i, m in enumerate(_TAG_COM_NOME.finditer(texto or "")):  # <nome_da_ferramenta>{...}</nome_da_ferramenta>
        nome = nome_valido(m.group(1), nomes)
        if nome:
            try:
                args = json.loads(m.group(2))
            except ValueError:
                args = (_reparar('"nome": "%s", %s' % (nome, m.group(2)), nomes) or {}).get("argumentos", {})
            chamadas.append({"id": f"g{i}", "nome": nome, "argumentos": args if isinstance(args, dict) else {}})
            inicio = m.start() if inicio is None else inicio
    if chamadas:
        return chamadas, inicio
    m = _CHAMADA_EM_TEXTO.match(texto or "")
    if m:
        c = _json_chamada(m.group(1), nomes)
        if c:
            c["id"] = "t0"
            return [c], 0
    return [], len(texto or "")


def chamada_escrita_como_texto(texto: str, nomes: set[str]) -> list[dict]:
    return chamadas_no_texto(texto, nomes)[0]


# ---------------- o ciclo ----------------
REPETIDA = ("Você já fez exatamente esta mesma chamada {n} vezes, com o mesmo resultado; ela NÃO foi repetida. "
            "Mude de abordagem: leia com atenção o resultado anterior, examine o arquivo ou dado envolvido e faça "
            "outra ação (por exemplo, ler o arquivo com o erro e editá-lo). Se não souber como seguir, diga isso à pessoa.")


async def _fixo(texto: str) -> str:
    return texto


async def _rodar_ferramentas(executor, chamadas, pulos: dict | None = None):
    """Roda as ferramentas em paralelo e repassa os eventos (como pedidos de aprovação) enquanto esperam."""
    pulos = pulos or {}
    tarefas = [asyncio.create_task(_fixo(pulos[c["id"]]) if c["id"] in pulos else executor.rodar(c["nome"], c["argumentos"]))
               for c in chamadas]
    pendentes = set(tarefas)
    espera_fila = None
    try:
        while pendentes:
            espera_fila = asyncio.create_task(executor.fila.get())
            feitos, _ = await asyncio.wait(pendentes | {espera_fila}, return_when=asyncio.FIRST_COMPLETED)
            if espera_fila in feitos:
                yield espera_fila.result()
            else:
                espera_fila.cancel()
            pendentes -= feitos
        while not executor.fila.empty():
            yield executor.fila.get_nowait()
        for c, t in zip(chamadas, tarefas):
            yield {"tipo": "_resultado", "chamada": c, "resultado": t.result()}
    finally:
        for t in tarefas + ([espera_fila] if espera_fila else []):
            if not t.done():
                t.cancel()


async def responder(motor, modelo: str, msgs: list[dict], definicoes: list[dict], executor,
                    temperatura: float = 0.6, pensar: bool = True, sistema_sem_ferramentas: str | None = None,
                    max_rodadas: int = 8, por_texto: bool = False):
    """Gera eventos para a tela: texto, pensamento, ferramenta, permissao, resultado, aviso, desfazer_texto."""
    msgs = [dict(m) for m in msgs]
    nomes = {d["function"]["name"] for d in definicoes}
    usar = bool(definicoes)
    sistema_original = msgs[0]["conteudo"] if msgs and msgs[0]["papel"] == "system" else ""

    def ligar_modo_texto():
        if msgs and msgs[0]["papel"] == "system":
            msgs[0] = {"papel": "system", "conteudo": sistema_original + instrucoes_por_texto(definicoes)}
        else:
            msgs.insert(0, {"papel": "system", "conteudo": instrucoes_por_texto(definicoes).strip()})

    if usar and por_texto:
        ligar_modo_texto()
    vistas: dict[str, int] = {}  # modelos pequenos às vezes repetem a mesma ação em círculo
    for rodada in range(max_rodadas + 1):
        ultima = rodada == max_rodadas
        nativo = usar and not por_texto and not ultima
        texto, chamadas = "", []
        try:
            async for ev in motor.conversar(msgs, modelo, ferramentas=definicoes if nativo else None,
                                            temperatura=temperatura, pensar=pensar, contexto=tamanho_contexto(msgs)):
                if ev["tipo"] == "texto":
                    texto += ev["texto"]
                    yield ev
                elif ev["tipo"] == "pensamento":
                    yield ev
                elif ev["tipo"] == "chamadas":
                    chamadas += ev["chamadas"]
        except SemFerramentas:
            if not usar or por_texto:
                raise MotorErro("O modelo recusou o pedido.")
            por_texto = True
            ligar_modo_texto()
            yield {"tipo": "aviso", "texto": f"O modelo {modelo} não tem suporte nativo a ferramentas; "
                                             "vou usá-las pelo modo de texto (funciona, mas é menos confiável)."}
            continue
        if not chamadas and usar and not ultima:
            chamadas, inicio = chamadas_no_texto(texto, nomes)
            if chamadas:
                yield {"tipo": "desfazer_texto", "tamanho": len(texto) - inicio}
                texto = texto[:inicio].rstrip()
        if not chamadas or ultima:
            return
        if por_texto:
            msgs.append({"papel": "assistant", "conteudo": (texto + "\n" if texto else "") + "\n".join(
                f'<ferramenta>{json.dumps({"nome": c["nome"], "argumentos": c["argumentos"]}, ensure_ascii=False)}</ferramenta>'
                for c in chamadas)})
        else:
            msgs.append({"papel": "assistant", "conteudo": texto, "chamadas": chamadas})
        for c in chamadas:
            yield {"tipo": "ferramenta", "id": c["id"], "nome": c["nome"], "argumentos": c["argumentos"],
                   "resumo": fer.resumo_chamada(c["nome"], c["argumentos"])}
        pulos = {}
        for c in chamadas:
            chave = c["nome"] + json.dumps(c["argumentos"], sort_keys=True, ensure_ascii=False)
            vistas[chave] = vistas.get(chave, 0) + 1
            if vistas[chave] > 2:
                pulos[c["id"]] = REPETIDA.format(n=vistas[chave] - 1)
        resultados_texto = []
        async for ev in _rodar_ferramentas(executor, chamadas, pulos):
            if ev["tipo"] != "_resultado":
                yield ev
                continue
            c, resultado = ev["chamada"], ev["resultado"]
            yield {"tipo": "resultado", "id": c["id"], "resultado": resultado[:4000]}
            if por_texto:
                resultados_texto.append(f"Resultado de {c['nome']}:\n{resultado}")
            else:
                msgs.append({"papel": "tool", "conteudo": resultado, "nome_ferramenta": c["nome"], "id_chamada": c["id"]})
        if por_texto:
            msgs.append({"papel": "user", "conteudo": "\n\n".join(resultados_texto) +
                         "\n\n(Agora continue: responda à pessoa ou use outra ferramenta.)"})
        if texto:
            yield {"tipo": "texto", "texto": "\n\n"}
