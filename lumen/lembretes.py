"""Lembretes e tarefas agendadas.

- aviso: na hora, o Lumen avisa (notificação no computador, na tela aberta e no Telegram).
- tarefa: na hora, o Lumen FAZ o pedido (ex.: "resuma as notícias") e manda o resultado.
Repetição: diario, dias_uteis, semanal, mensal.
"""
import asyncio
import calendar
import datetime as dt
import re

REPETICOES = {"", "diario", "dias_uteis", "semanal", "mensal"}
UNIDADES = {"min": 60, "minuto": 60, "minutos": 60, "m": 60, "h": 3600, "hora": 3600, "horas": 3600,
            "dia": 86400, "dias": 86400, "d": 86400, "semana": 604800, "semanas": 604800}


class ErroData(ValueError):
    pass


def interpretar_quando(texto: str, agora: dt.datetime | None = None) -> dt.datetime:
    """Aceita '2026-12-01 09:00', '01/12/2026 09:00', '09:00' (hoje ou amanhã), 'em 10 minutos', 'amanhã 8h'."""
    agora = agora or dt.datetime.now()
    t = re.sub(r"\b(a partir das|às|as)\b", " ", (texto or "").strip().lower())
    t = re.sub(r"\s+", " ", t).strip()
    m = re.fullmatch(r"(?:em|daqui a|daqui)?\s*(\d+(?:[.,]\d+)?)\s*([a-zç]+)", t)
    if m and m.group(2) in UNIDADES:
        return agora + dt.timedelta(seconds=float(m.group(1).replace(",", ".")) * UNIDADES[m.group(2)])
    base = agora.date()
    if t.startswith("amanhã") or t.startswith("amanha"):
        base = base + dt.timedelta(days=1)
        t = t.split(" ", 1)[1] if " " in t else "09:00"
    elif t.startswith("hoje"):
        t = t.split(" ", 1)[1] if " " in t else agora.strftime("%H:%M")
    t = re.sub(r"^(\d{1,2})h(\d{2})?$", lambda x: f"{x.group(1)}:{x.group(2) or '00'}", t)
    t = t.replace("t", " ") if re.match(r"\d{4}-\d{2}-\d{2}t", t) else t
    t = re.sub(r"(\d{1,2})h(\d{2})?\b", lambda x: f"{x.group(1)}:{x.group(2) or '00'}", t)
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%y %H:%M", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            d = dt.datetime.strptime(t[:19], fmt)
            if fmt in ("%Y-%m-%d", "%d/%m/%Y"):
                d = d.replace(hour=9)
            return d
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
    if m:
        d = dt.datetime.combine(base, dt.time(int(m.group(1)) % 24, int(m.group(2)) % 60))
        if d <= agora and base == agora.date():
            d += dt.timedelta(days=1)
        return d
    raise ErroData(f"Não entendi a data '{texto}'. Use AAAA-MM-DD HH:MM, HH:MM ou 'em 10 minutos'.")


def proxima(quando: dt.datetime, repetir: str, agora: dt.datetime) -> dt.datetime | None:
    """Próxima ocorrência depois de `agora` (pula as que ficaram para trás se o computador estava desligado)."""
    if not repetir:
        return None
    d = quando
    for _ in range(4000):
        if repetir == "diario":
            d += dt.timedelta(days=1)
        elif repetir == "dias_uteis":
            d += dt.timedelta(days=1)
            while d.weekday() >= 5:
                d += dt.timedelta(days=1)
        elif repetir == "semanal":
            d += dt.timedelta(days=7)
        elif repetir == "mensal":
            mes = d.month % 12 + 1
            ano = d.year + (d.month == 12)
            d = d.replace(year=ano, month=mes, day=min(d.day, calendar.monthrange(ano, mes)[1]))
        else:
            return None
        if d > agora:
            return d
    return None


def descrever(l: dict) -> str:
    quando = dt.datetime.fromtimestamp(l["quando"]).strftime("%d/%m/%Y %H:%M")
    rep = {"diario": ", todo dia", "dias_uteis": ", de segunda a sexta", "semanal": ", toda semana", "mensal": ", todo mês"}.get(l["repetir"], "")
    tipo = "tarefa" if l["tipo"] == "tarefa" else "lembrete"
    return f"[{l['id']}] {tipo} em {quando}{rep}: {l['texto']}"


class Agendador:
    """Confere os lembretes a cada poucos segundos e dispara os vencidos."""

    def __init__(self, banco, disparar, intervalo: float = 15):
        self.banco, self.disparar, self.intervalo = banco, disparar, intervalo
        self._tarefa = None

    async def verificar(self, agora: dt.datetime | None = None) -> int:
        agora = agora or dt.datetime.now()
        vencidos = self.banco.lembretes_vencidos(agora.timestamp())
        for l in vencidos:
            seguinte = proxima(dt.datetime.fromtimestamp(l["quando"]), l["repetir"], agora)
            if seguinte:
                self.banco.atualizar_lembrete(l["id"], quando=seguinte.timestamp(), disparos=l["disparos"] + 1)
            else:
                self.banco.atualizar_lembrete(l["id"], ativo=0, disparos=l["disparos"] + 1)
            try:
                await self.disparar(l)
            except Exception as e:  # noqa: BLE001
                print(f"[lembrete {l['id']}] falhou: {e}")
        return len(vencidos)

    async def _laco(self):
        while True:
            try:
                await self.verificar()
            except Exception as e:  # noqa: BLE001
                print(f"[agendador] {e}")
            await asyncio.sleep(self.intervalo)

    def iniciar(self):
        if not self._tarefa:
            self._tarefa = asyncio.create_task(self._laco())

    def parar(self):
        if self._tarefa:
            self._tarefa.cancel()
            self._tarefa = None
