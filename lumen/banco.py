"""Armazenamento local (SQLite): conversas, mensagens, memórias, documentos e ajustes. Nada sai do seu computador."""
import json
import re
import sqlite3
import threading
import time
import uuid
from pathlib import Path

AJUSTES_PADRAO = {
    "nome_usuario": "",
    "instrucoes": "",
    "modelo": "",
    "temperatura": 0.6,
    "ferramenta_web": True,
    "ferramenta_codigo": False,  # rodar código no seu computador: desligado até você ligar
    "ferramenta_memoria": True,
    "falar_respostas": False,
    "voz": "",
    "pensar": True,  # modelos que "pensam antes de responder" (qwen3, deepseek-r1)
}


def _agora() -> float:
    return time.time()


def _id() -> str:
    return uuid.uuid4().hex[:16]


class Banco:
    def __init__(self, caminho: str | Path):
        self.caminho = str(caminho)
        if self.caminho != ":memory:":
            Path(self.caminho).parent.mkdir(parents=True, exist_ok=True)
        self._trava = threading.RLock()
        self.con = sqlite3.connect(self.caminho, check_same_thread=False)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA foreign_keys=ON")
        self._criar()

    def _criar(self):
        with self._trava, self.con:
            self.con.executescript(
                """
                CREATE TABLE IF NOT EXISTS conversas(
                    id TEXT PRIMARY KEY, titulo TEXT, criada REAL, atualizada REAL, fixada INTEGER DEFAULT 0);
                CREATE TABLE IF NOT EXISTS mensagens(
                    id TEXT PRIMARY KEY, conversa_id TEXT REFERENCES conversas(id) ON DELETE CASCADE,
                    papel TEXT, conteudo TEXT, pensamento TEXT DEFAULT '', ferramentas TEXT DEFAULT '[]',
                    anexos TEXT DEFAULT '[]', modelo TEXT DEFAULT '', criada REAL);
                CREATE INDEX IF NOT EXISTS ix_msg ON mensagens(conversa_id, criada);
                CREATE TABLE IF NOT EXISTS memorias(id TEXT PRIMARY KEY, texto TEXT, criada REAL);
                CREATE TABLE IF NOT EXISTS documentos(id TEXT PRIMARY KEY, nome TEXT, caracteres INTEGER, criado REAL);
                CREATE VIRTUAL TABLE IF NOT EXISTS trechos USING fts5(documento_id UNINDEXED, nome UNINDEXED, texto,
                    tokenize='unicode61 remove_diacritics 2');
                CREATE TABLE IF NOT EXISTS ajustes(chave TEXT PRIMARY KEY, valor TEXT);
                """
            )

    # ---------- conversas ----------
    def criar_conversa(self, titulo: str = "Nova conversa") -> dict:
        c = {"id": _id(), "titulo": titulo, "criada": _agora(), "atualizada": _agora(), "fixada": 0}
        with self._trava, self.con:
            self.con.execute("INSERT INTO conversas VALUES(:id,:titulo,:criada,:atualizada,:fixada)", c)
        return c

    def conversas(self) -> list[dict]:
        with self._trava:
            rows = self.con.execute("SELECT * FROM conversas ORDER BY fixada DESC, atualizada DESC").fetchall()
        return [dict(r) for r in rows]

    def conversa(self, cid: str) -> dict | None:
        with self._trava:
            r = self.con.execute("SELECT * FROM conversas WHERE id=?", (cid,)).fetchone()
        return dict(r) if r else None

    def atualizar_conversa(self, cid: str, **campos):
        permitidos = {k: v for k, v in campos.items() if k in ("titulo", "fixada", "atualizada")}
        if not permitidos:
            return
        sets = ",".join(f"{k}=?" for k in permitidos)
        with self._trava, self.con:
            self.con.execute(f"UPDATE conversas SET {sets} WHERE id=?", (*permitidos.values(), cid))

    def apagar_conversa(self, cid: str):
        with self._trava, self.con:
            self.con.execute("DELETE FROM conversas WHERE id=?", (cid,))

    def buscar_conversas(self, termo: str) -> list[dict]:
        t = f"%{termo}%"
        with self._trava:
            rows = self.con.execute(
                """SELECT DISTINCT c.* FROM conversas c LEFT JOIN mensagens m ON m.conversa_id=c.id
                   WHERE c.titulo LIKE ? OR m.conteudo LIKE ? ORDER BY c.atualizada DESC LIMIT 50""",
                (t, t),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------- mensagens ----------
    def adicionar_mensagem(self, cid, papel, conteudo, pensamento="", ferramentas=None, anexos=None, modelo="") -> dict:
        m = {
            "id": _id(), "conversa_id": cid, "papel": papel, "conteudo": conteudo, "pensamento": pensamento or "",
            "ferramentas": json.dumps(ferramentas or [], ensure_ascii=False),
            "anexos": json.dumps(anexos or [], ensure_ascii=False), "modelo": modelo, "criada": _agora(),
        }
        with self._trava, self.con:
            self.con.execute(
                "INSERT INTO mensagens VALUES(:id,:conversa_id,:papel,:conteudo,:pensamento,:ferramentas,:anexos,:modelo,:criada)", m
            )
            self.con.execute("UPDATE conversas SET atualizada=? WHERE id=?", (m["criada"], cid))
        return self._msg(m)

    @staticmethod
    def _msg(r) -> dict:
        d = dict(r)
        d["ferramentas"] = json.loads(d.get("ferramentas") or "[]")
        d["anexos"] = json.loads(d.get("anexos") or "[]")
        return d

    def mensagens(self, cid: str) -> list[dict]:
        with self._trava:
            rows = self.con.execute("SELECT * FROM mensagens WHERE conversa_id=? ORDER BY criada, rowid", (cid,)).fetchall()
        return [self._msg(r) for r in rows]

    def apagar_mensagens_desde(self, cid: str, mid: str):
        """Apaga a mensagem `mid` e todas as que vieram depois dela (usado para editar e regenerar)."""
        with self._trava, self.con:
            r = self.con.execute("SELECT criada, rowid FROM mensagens WHERE id=? AND conversa_id=?", (mid, cid)).fetchone()
            if not r:
                return
            self.con.execute(
                "DELETE FROM mensagens WHERE conversa_id=? AND (criada>? OR (criada=? AND rowid>=?))",
                (cid, r["criada"], r["criada"], r["rowid"]),
            )

    # ---------- memórias ----------
    def memorias(self) -> list[dict]:
        with self._trava:
            return [dict(r) for r in self.con.execute("SELECT * FROM memorias ORDER BY criada").fetchall()]

    def adicionar_memoria(self, texto: str) -> dict:
        texto = texto.strip()[:500]
        for m in self.memorias():
            if m["texto"].lower() == texto.lower():
                return m
        m = {"id": _id(), "texto": texto, "criada": _agora()}
        with self._trava, self.con:
            self.con.execute("INSERT INTO memorias VALUES(:id,:texto,:criada)", m)
        return m

    def apagar_memoria(self, mid: str):
        with self._trava, self.con:
            self.con.execute("DELETE FROM memorias WHERE id=?", (mid,))

    # ---------- documentos (base de conhecimento) ----------
    def adicionar_documento(self, nome: str, texto: str, tamanho_trecho: int = 1200) -> dict:
        d = {"id": _id(), "nome": nome, "caracteres": len(texto), "criado": _agora()}
        trechos = dividir_em_trechos(texto, tamanho_trecho)
        with self._trava, self.con:
            self.con.execute("INSERT INTO documentos VALUES(:id,:nome,:caracteres,:criado)", d)
            self.con.executemany(
                "INSERT INTO trechos(documento_id, nome, texto) VALUES(?,?,?)", [(d["id"], nome, t) for t in trechos]
            )
        d["trechos"] = len(trechos)
        return d

    def documentos(self) -> list[dict]:
        with self._trava:
            return [dict(r) for r in self.con.execute("SELECT * FROM documentos ORDER BY criado DESC").fetchall()]

    def apagar_documento(self, did: str):
        with self._trava, self.con:
            self.con.execute("DELETE FROM documentos WHERE id=?", (did,))
            self.con.execute("DELETE FROM trechos WHERE documento_id=?", (did,))

    def buscar_trechos(self, consulta: str, limite: int = 5) -> list[dict]:
        palavras = [p for p in re.findall(r"\w+", consulta.lower()) if len(p) > 2]
        if not palavras:
            return []
        q = " OR ".join(f'"{p}"' for p in palavras[:20])
        with self._trava:
            rows = self.con.execute(
                "SELECT nome, texto, bm25(trechos) AS nota FROM trechos WHERE trechos MATCH ? ORDER BY nota LIMIT ?",
                (q, limite),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------- ajustes ----------
    def ajustes(self) -> dict:
        a = dict(AJUSTES_PADRAO)
        with self._trava:
            for r in self.con.execute("SELECT chave, valor FROM ajustes").fetchall():
                if r["chave"] in a:
                    a[r["chave"]] = json.loads(r["valor"])
        return a

    def salvar_ajustes(self, novos: dict) -> dict:
        with self._trava, self.con:
            for k, v in novos.items():
                if k not in AJUSTES_PADRAO:
                    continue
                padrao = AJUSTES_PADRAO[k]
                if isinstance(padrao, bool):
                    v = bool(v)
                elif isinstance(padrao, float):
                    v = max(0.0, min(2.0, float(v)))
                else:
                    v = str(v)[:4000]
                self.con.execute("INSERT OR REPLACE INTO ajustes VALUES(?,?)", (k, json.dumps(v, ensure_ascii=False)))
        return self.ajustes()


def dividir_em_trechos(texto: str, tamanho: int = 1200) -> list[str]:
    """Divide em pedaços de ~`tamanho` caracteres, respeitando parágrafos quando possível."""
    paragrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    trechos, atual = [], ""
    for p in paragrafos:
        while len(p) > tamanho:
            corte = p.rfind(" ", 0, tamanho)
            corte = corte if corte > tamanho // 2 else tamanho
            if atual:
                trechos.append(atual)
                atual = ""
            trechos.append(p[:corte].strip())
            p = p[corte:].strip()
        if len(atual) + len(p) + 2 > tamanho and atual:
            trechos.append(atual)
            atual = p
        else:
            atual = f"{atual}\n\n{p}" if atual else p
    if atual:
        trechos.append(atual)
    return trechos
