// Lumen: tela de conversa. Sem bibliotecas externas.
(() => {
  "use strict";
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const esc = window.Markdown.esc;

  // ---------------- ícones ----------------
  const P = {
    painel: '<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>',
    mais: '<path d="M12 5v14M5 12h14"/>',
    lupa: '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    lua: '<path d="M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z"/>',
    sol: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
    baixo: '<path d="m6 9 6 6 6-6"/>',
    baixar: '<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>',
    onda: '<path d="M3 12h2M7 8v8M11 5v14M15 9v6M19 7v10M21 12h0"/>',
    clipe: '<path d="m20 11-8.5 8.5a5 5 0 0 1-7-7L13 4a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-3-3L14 7"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    seta: '<path d="M12 19V5M5 12l7-7 7 7"/>',
    parar: '<rect x="7" y="7" width="10" height="10" rx="2" fill="currentColor"/>',
    pessoa: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
    chip: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>',
    "chave-ing": '<path d="M14.7 6.3a4 4 0 0 0-5.4 5.2L3 17.8V21h3.2l6.3-6.3a4 4 0 0 0 5.2-5.4l-2.5 2.5-2.5-.5-.5-2.5Z"/>',
    cerebro: '<path d="M12 3v18M12 7a3 3 0 0 0-5-2.2A3 3 0 0 0 4 8a3 3 0 0 0-1 5 3.5 3.5 0 0 0 3 5 3 3 0 0 0 6 1M12 7a3 3 0 0 1 5-2.2A3 3 0 0 1 20 8a3 3 0 0 1 1 5 3.5 3.5 0 0 1-3 5 3 3 0 0 1-6 1"/>',
    livro: '<path d="M4 19V5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2 2 2 0 0 0 2 2h14"/>',
    elo: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7L11.5 6.8M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1.5-1.5"/>',
    x: '<path d="M6 6l12 12M18 6 6 18"/>',
    copiar: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    recarregar: '<path d="M20 11a8 8 0 1 0-2.3 5.7M20 4v7h-7"/>',
    lapis: '<path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z"/>',
    som: '<path d="M4 9v6h4l5 4V5L8 9H4Z"/><path d="M16 9a4 4 0 0 1 0 6M18.5 6.5a7.5 7.5 0 0 1 0 11"/>',
    lixo: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    pino: '<path d="M9 4h6l-1 6 4 3H6l4-3-1-6ZM12 13v8"/>',
    check: '<path d="m5 12 5 5 9-10"/>',
    tela: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    celular: '<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/>',
    pasta: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    sino: '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 8 3 8H3s3-1 3-8M10 20a2 2 0 0 0 4 0"/>',
    estrela: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9Z"/>',
    joinha: '<path d="M7 11v9H4v-9h3Zm0 0 4-7a2 2 0 0 1 3 2l-1 4h5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 16.8 20H7"/>',
    "joinha-baixo": '<path d="M17 13V4h3v9h-3Zm0 0-4 7a2 2 0 0 1-3-2l1-4H6a2 2 0 0 1-2-2.3l1.2-6A2 2 0 0 1 7.2 4H17"/>',
    cadeado: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  };
  const icone = (n) => `<svg class="icone" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[n] || ""}</svg>`;
  const pintarIcones = (raiz = document) => $$("[data-icone]", raiz).forEach((el) => { el.innerHTML = icone(el.dataset.icone); });
  const GEMA = '<div class="gema"><div class="halo"></div><div class="anel"></div><div class="nucleo"></div></div>';

  // ---------------- estado ----------------
  const E = { nome: "Lumen", conversaId: null, conversas: [], ajustes: {}, modelo: "", modelos: [], gerando: false,
    controlador: null, anexos: [], mensagens: [], estado: null };

  function avisar(texto, ms = 2600) {
    const el = $("#aviso-rapido");
    el.textContent = texto; el.classList.add("visivel");
    clearTimeout(avisar.t); avisar.t = setTimeout(() => el.classList.remove("visivel"), ms);
  }

  function chave() { try { return localStorage.getItem("lumen_chave") || ""; } catch (e) { return ""; } }

  let pedidoChave = null;
  function pedirChave(erro) {
    if (pedidoChave) return pedidoChave;
    pedidoChave = new Promise((ok) => {
      const d = $("#entrar");
      $("#entrar-erro").classList.toggle("oculto", !erro);
      $("#entrar-form").onsubmit = (e) => {
        e.preventDefault();
        const k = $("#entrar-chave").value.trim();
        if (!k) return;
        try { localStorage.setItem("lumen_chave", k); } catch (er) {}
        d.close(); pedidoChave = null; ok(k);
      };
      d.addEventListener("cancel", (e) => e.preventDefault(), { once: true });
      if (!d.open) d.showModal();
      setTimeout(() => $("#entrar-chave").focus(), 50);
    });
    return pedidoChave;
  }

  async function api(caminho, opcoes = {}) {
    const cab = { ...(opcoes.headers || {}) };
    if (opcoes.json !== undefined) { cab["Content-Type"] = "application/json"; opcoes.body = JSON.stringify(opcoes.json); }
    if (chave()) cab["X-Chave"] = chave();
    const r = await fetch(caminho, { ...opcoes, headers: cab });
    if (r.status === 401) {
      await pedirChave(!!chave());
      return api(caminho, opcoes);
    }
    if (opcoes.cru) return r;
    if (!r.ok) {
      let msg = `Erro ${r.status}`;
      try { const d = await r.json(); msg = d.detail || msg; } catch (e) {}
      throw new Error(msg);
    }
    return r.json();
  }

  async function* lerEventos(resposta) {
    const leitor = resposta.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await leitor.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const bloco = buf.slice(0, i); buf = buf.slice(i + 2);
        for (const linha of bloco.split("\n")) if (linha.startsWith("data: ")) { try { yield JSON.parse(linha.slice(6)); } catch (e) {} }
      }
    }
  }

  // ---------------- inicialização ----------------
  async function iniciar() {
    pintarIcones();
    atualizarIconeTema();
    ligarEventos();
    await carregarEstado();
    await carregarConversas();
    ouvirAvisos();
    const id = location.hash.slice(1);
    if (id && E.conversas.some((c) => c.id === id)) abrirConversa(id); else mostrarVazio();
    if (window.innerWidth <= 820) document.body.classList.remove("lateral-aberta");
    $("#entrada").focus();
  }

  async function carregarEstado() {
    try {
      const s = await api("/api/estado");
      E.estado = s; E.nome = s.nome; E.ajustes = s.ajustes; E.modelo = s.modelo; E.modelos = s.modelos;
      document.title = s.nome;
      $("#nome-ia").textContent = s.nome;
      $("#entrada").placeholder = `Escreva para o ${s.nome}...`;
      preencherModelos();
      const ok = s.motor_ok && s.modelos.length;
      const ponto = $("#estado-motor");
      ponto.className = "estado-motor " + (ok ? "ok" : "erro");
      ponto.title = ok ? `Conectado ao ${s.motor === "ollama" ? "Ollama" : "servidor de IA"}` : (s.erro_motor || "Nenhum modelo instalado");
      const nomeU = (s.ajustes.nome_usuario || "").trim();
      $("#nome-usuario").textContent = nomeU || "Ajustes";
      $("#avatar").textContent = nomeU ? nomeU[0].toUpperCase() : "?";
      mostrarAvisoMotor(s);
    } catch (e) {
      $("#estado-motor").className = "estado-motor erro";
      avisar("Não consegui falar com o servidor do Lumen.");
    }
  }

  function mostrarAvisoMotor(s) {
    const el = $("#aviso-motor");
    if (s.motor_ok && s.modelos.length) { el.classList.add("oculto"); return; }
    el.classList.remove("oculto");
    if (!s.motor_ok) {
      el.innerHTML = `<h3>Falta ligar o motor de IA</h3><div>${esc(s.erro_motor || "")}</div>
        <ol><li>Instale o Ollama (grátis) em <a href="https://ollama.com/download" target="_blank" rel="noopener">ollama.com/download</a> e abra-o.</li>
        <li>Volte aqui e clique em <b>Baixar modelo</b>. Recomendado para seu computador: <b>${esc(s.recomendado.nome)}</b>.</li></ol>
        <div class="linha-botoes" style="margin-top:10px"><button class="botao" data-acao="recarregar">Já instalei, tentar de novo</button></div>`;
    } else {
      el.innerHTML = `<h3>Baixe o primeiro modelo</h3><div>O Ollama está funcionando, mas ainda não tem nenhum modelo. Para o seu computador (${s.ram_gb} GB de memória), recomendo <b>${esc(s.recomendado.nome)}</b>: ${esc(s.recomendado.descricao)}</div>
        <div class="linha-botoes" style="margin-top:10px"><button class="botao primario" data-acao="baixar-recomendado">Baixar ${esc(s.recomendado.nome)}</button><button class="botao" data-acao="abrir-modelos">Ver outros</button></div>`;
    }
  }

  function preencherModelos() {
    const sel = $("#modelo");
    const escolhido = E.ajustes.modelo || "";
    const opcoes = [`<option value="">Automático${E.modelo ? ` (${esc(E.modelo)})` : ""}</option>`];
    for (const m of E.modelos) opcoes.push(`<option value="${esc(m.nome)}">${esc(m.nome)}${m.parametros ? ` · ${esc(m.parametros)}` : ""}</option>`);
    if (!E.modelos.length) opcoes.push('<option value="" disabled>Nenhum modelo instalado</option>');
    sel.innerHTML = opcoes.join("");
    sel.value = E.modelos.some((m) => m.nome === escolhido) ? escolhido : "";
  }

  // ---------------- conversas na lateral ----------------
  async function carregarConversas(busca = "") {
    E.conversas = await api("/api/conversas" + (busca ? `?busca=${encodeURIComponent(busca)}` : ""));
    desenharLista();
  }

  function grupoDe(c) {
    if (c.fixada) return "Fixadas";
    const d = new Date(c.atualizada * 1000), hoje = new Date();
    const dias = Math.floor((new Date(hoje.toDateString()) - new Date(d.toDateString())) / 864e5);
    if (dias <= 0) return "Hoje";
    if (dias === 1) return "Ontem";
    if (dias < 7) return "Últimos 7 dias";
    if (dias < 30) return "Últimos 30 dias";
    return "Mais antigas";
  }

  function desenharLista() {
    const el = $("#lista-conversas");
    if (!E.conversas.length) { el.innerHTML = `<div class="grupo">Suas conversas aparecem aqui.</div>`; return; }
    let html = "", ultimo = "";
    for (const c of E.conversas) {
      const g = grupoDe(c);
      if (g !== ultimo) { html += `<div class="grupo">${g}</div>`; ultimo = g; }
      html += `<div class="item-conversa${c.id === E.conversaId ? " ativa" : ""}" data-id="${c.id}">
        <button class="titulo" data-acao="abrir" title="${esc(c.titulo)}">${esc(c.titulo)}</button>
        <span class="acoes">
          <button class="botao-icone" data-acao="fixar" title="${c.fixada ? "Desafixar" : "Fixar"}" aria-label="Fixar">${icone("pino")}</button>
          <button class="botao-icone" data-acao="renomear" title="Renomear" aria-label="Renomear">${icone("lapis")}</button>
          <button class="botao-icone" data-acao="apagar" title="Apagar" aria-label="Apagar">${icone("lixo")}</button>
        </span></div>`;
    }
    el.innerHTML = html;
  }

  async function acaoLista(ev) {
    const b = ev.target.closest("[data-acao]"); if (!b) return;
    const item = b.closest(".item-conversa"); const id = item.dataset.id;
    const c = E.conversas.find((x) => x.id === id);
    if (b.dataset.acao === "abrir") { abrirConversa(id); fecharLateralCelular(); }
    if (b.dataset.acao === "fixar") { await api(`/api/conversas/${id}`, { method: "PATCH", json: { fixada: !c.fixada } }); carregarConversas(); }
    if (b.dataset.acao === "renomear") {
      const t = prompt("Novo nome da conversa:", c.titulo);
      if (t && t.trim()) { await api(`/api/conversas/${id}`, { method: "PATCH", json: { titulo: t.trim() } }); carregarConversas(); }
    }
    if (b.dataset.acao === "apagar") {
      if (!confirm(`Apagar "${c.titulo}"? Não dá para desfazer.`)) return;
      await api(`/api/conversas/${id}`, { method: "DELETE" });
      if (id === E.conversaId) novaConversa();
      carregarConversas();
    }
  }

  // ---------------- telas ----------------
  const SUGESTOES = [
    ["Pesquise as notícias de hoje", "e me dê um resumo em 5 tópicos, com as fontes"],
    ["Explique como funciona", "uma inteligência artificial, como se eu tivesse 12 anos"],
    ["Escreva um programa em Python", "que organize os arquivos de uma pasta por tipo"],
    ["Me ajude a planejar", "uma rotina de estudos de 30 minutos por dia"],
  ];

  function mostrarProjeto() {
    const p = (E.conversa && E.conversa.projeto) || E.projetoNovo || "";
    $("#projeto").classList.toggle("ativo", !!p);
    $("#projeto-nome").textContent = p ? p.replace(/[\\/]+$/, "").split(/[\\/]/).pop() : "Projeto";
    $("#projeto").title = p ? `Projeto aberto: ${p} (clique para trocar ou fechar)` : "Abrir uma pasta de projeto de código";
  }

  async function escolherProjeto() {
    const atual = (E.conversa && E.conversa.projeto) || E.projetoNovo || "";
    const p = prompt("Pasta do projeto de código (ex.: ~/projetos/meu-app).\nO Lumen poderá ler, buscar, editar (com sua aprovação) e rodar testes nela. Deixe vazio para fechar.", atual);
    if (p === null) return;
    if (!E.conversaId) { E.projetoNovo = p.trim(); mostrarProjeto(); if (p.trim()) avisar("Projeto escolhido. Ele vale para a conversa que você começar agora."); return; }
    try {
      E.conversa = await api(`/api/conversas/${E.conversaId}`, { method: "PATCH", json: { projeto: p.trim() } });
      mostrarProjeto();
      avisar(p.trim() ? `Projeto aberto: ${E.conversa.projeto}` : "Projeto fechado.");
    } catch (e) { avisar(e.message, 6000); }
  }

  function mostrarVazio() {
    E.conversaId = null; E.mensagens = []; E.conversa = null;
    mostrarProjeto();
    history.replaceState(null, "", location.pathname);
    $("#mensagens").innerHTML = "";
    $("#vazio").classList.remove("oculto");
    const n = (E.ajustes.nome_usuario || "").trim();
    const h = new Date().getHours();
    const periodo = h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
    $("#saudacao").textContent = `${periodo}${n ? ", " + n : ""}. Em que posso ajudar?`;
    $("#sugestoes").innerHTML = SUGESTOES.map(([a, b]) => `<button data-texto="${esc(a + " " + b)}"><b>${esc(a)}</b>${esc(b)}</button>`).join("");
    desenharLista();
  }

  function novaConversa() {
    if (E.gerando) parar();
    mostrarVazio();
    $("#entrada").focus();
    fecharLateralCelular();
  }

  async function abrirConversa(id) {
    if (E.gerando) parar();
    const d = await api(`/api/conversas/${id}`);
    E.conversaId = id; E.mensagens = d.mensagens; E.conversa = d.conversa; E.projetoNovo = "";
    mostrarProjeto();
    history.replaceState(null, "", "#" + id);
    $("#vazio").classList.add("oculto");
    desenharMensagens();
    desenharLista();
    rolarFim(true);
  }

  function desenharMensagens() {
    const el = $("#mensagens");
    el.innerHTML = "";
    E.mensagens.forEach((m, i) => el.appendChild(elementoMensagem(m, i === E.mensagens.length - 1)));
  }

  function elementoMensagem(m, ultima) {
    const div = document.createElement("div");
    div.className = `msg ${m.papel}${ultima ? " ultima" : ""}`;
    div.dataset.id = m.id || "";
    if (m.papel === "user") {
      const anexos = (m.anexos || []).map((a) => a.tipo === "imagem"
        ? `<img src="data:${esc(a.mime || "image/png")};base64,${a.dados}" alt="${esc(a.nome || "imagem")}">`
        : `<span class="ficha">${icone("clipe")}${esc(a.nome || "arquivo")}</span>`).join("");
      div.innerHTML = `<div style="display:flex;flex-direction:column;align-items:flex-end;max-width:100%;width:100%">
        ${anexos ? `<div class="anexos-msg">${anexos}</div>` : ""}
        ${m.conteudo ? `<div class="balao">${esc(m.conteudo)}</div>` : ""}
        <div class="acoes-msg">
          <button class="botao-icone" data-acao="copiar" title="Copiar" aria-label="Copiar">${icone("copiar")}</button>
          <button class="botao-icone" data-acao="editar" title="Editar" aria-label="Editar">${icone("lapis")}</button>
        </div></div>`;
    } else {
      div.innerHTML = `<div class="lado">${GEMA}</div><div class="corpo">
        <details class="pensamento oculto"><summary>Pensamento</summary><div class="conteudo-pens"></div></details>
        <div class="ferramentas"></div><div class="avisos"></div>
        <div class="texto"></div>
        <div class="acoes-msg">
          <button class="botao-icone" data-acao="copiar" title="Copiar" aria-label="Copiar">${icone("copiar")}</button>
          <button class="botao-icone" data-acao="falar" title="Ler em voz alta" aria-label="Ler em voz alta">${icone("som")}</button>
          <button class="botao-icone" data-acao="regenerar" title="Responder de novo" aria-label="Responder de novo">${icone("recarregar")}</button>
          <button class="botao-icone${m.avaliacao === 1 ? " marcado" : ""}" data-acao="gostei" title="Boa resposta" aria-label="Boa resposta">${icone("joinha")}</button>
          <button class="botao-icone${m.avaliacao === -1 ? " marcado" : ""}" data-acao="nao-gostei" title="Resposta ruim" aria-label="Resposta ruim">${icone("joinha-baixo")}</button>
        </div></div>`;
      if (m.pensamento) { const p = $(".pensamento", div); p.classList.remove("oculto"); $(".conteudo-pens", p).textContent = m.pensamento; }
      for (const f of m.ferramentas || []) adicionarFerramenta(div, f, true);
      $(".texto", div).innerHTML = window.Markdown.render(m.conteudo || "");
      if (m.modelo) $(".acoes-msg", div).insertAdjacentHTML("beforeend", `<span style="font-size:12px;color:var(--texto-3);align-self:center;margin-left:6px">${esc(m.modelo)}</span>`);
    }
    return div;
  }

  function adicionarFerramenta(div, f, pronta) {
    const caixa = $(".ferramentas", div);
    const d = document.createElement("details");
    d.className = "ferramenta"; d.dataset.id = f.id;
    d.innerHTML = `<summary>${pronta ? icone("check") : '<span class="girando"></span>'}<span>${esc(f.resumo || f.nome)}</span></summary><pre>${esc(f.resultado || "")}</pre>`;
    caixa.appendChild(d);
    return d;
  }

  function cartaoPermissao(ev) {
    const d = document.createElement("div");
    d.className = "permissao"; d.dataset.pid = ev.id; d.dataset.nome = ev.nome;
    d.innerHTML = `<div class="perm-topo">${icone("cadeado")}<b>Posso fazer isto?</b> ${esc(ev.resumo)}</div>
      ${ev.detalhes ? `<pre>${ev.nome === "editar_arquivo" ? colorirDiff(ev.detalhes) : esc(ev.detalhes)}</pre>` : ""}
      <div class="linha-botoes"><button class="botao primario pequeno" data-perm="sim">Aprovar</button>
      <button class="botao pequeno" data-perm="sempre" title="Não perguntar de novo para este tipo de ação">Sempre permitir</button>
      <button class="botao pequeno perigo" data-perm="nao">Negar</button></div>`;
    return d;
  }

  function colorirDiff(t) {
    return t.split("\n").map((l) => l.startsWith("+ ") ? `<span class="linha-mais">${esc(l)}</span>`
      : l.startsWith("- ") ? `<span class="linha-menos">${esc(l)}</span>` : esc(l) + "\n").join("");
  }

  function desenharPlano(div, passos) {
    let caixa = $(".plano", div);
    if (!caixa) { caixa = document.createElement("div"); caixa.className = "plano"; $(".ferramentas", div).prepend(caixa); }
    const marca = { pendente: "☐", fazendo: "▶", feito: "☑" };
    caixa.innerHTML = "<b>Plano</b>" + passos.map((p) => `<div class="${p.estado}">${marca[p.estado] || "☐"} ${esc(p.texto)}</div>`).join("");
  }

  async function responderPermissao(botao) {
    const card = botao.closest(".permissao"); const tipo = botao.dataset.perm;
    const aprovar = tipo !== "nao";
    try {
      await api(`/api/permissoes/${card.dataset.pid}`, { method: "POST", json: { aprovar, sempre: tipo === "sempre" } });
    } catch (e) { avisar(e.message); }
    const txt = aprovar ? (tipo === "sempre" ? "Aprovado (e liberado para as próximas vezes)." : "Aprovado.") : "Negado.";
    $$(`.permissao[data-pid="${CSS.escape(card.dataset.pid)}"] .linha-botoes`).forEach((l) => (l.outerHTML = `<div class="decisao">${txt}</div>`));
    if (E.vozAtiva) { $("#voz-permissao").innerHTML = ""; $("#voz-estado").textContent = "Pensando..."; }
    if (tipo === "sempre") { E.ajustes.ferramentas_liberadas = [...(E.ajustes.ferramentas_liberadas || []), card.dataset.nome]; }
  }

  function rolarFim(forcar) {
    const r = $("#rolagem");
    const perto = r.scrollHeight - r.scrollTop - r.clientHeight < 160;
    if (forcar || perto) r.scrollTop = r.scrollHeight;
  }

  // ---------------- enviar e receber ----------------
  async function enviar(texto, { acao = "nova", mensagemId = null } = {}) {
    if (E.gerando) return;
    texto = (texto ?? $("#entrada").value).trim();
    const anexos = acao === "nova" ? E.anexos.slice() : null;
    if (acao === "nova" && !texto && !anexos.length) return;
    pararFala();
    if (!E.conversaId) {
      let c = await api("/api/conversas", { method: "POST" });
      if (E.projetoNovo) {
        try { c = await api(`/api/conversas/${c.id}`, { method: "PATCH", json: { projeto: E.projetoNovo } }); }
        catch (e) { avisar(e.message, 6000); }
        E.projetoNovo = "";
      }
      E.conversaId = c.id; E.mensagens = []; E.conversa = c; mostrarProjeto();
      history.replaceState(null, "", "#" + c.id);
      $("#vazio").classList.add("oculto");
      $("#mensagens").innerHTML = "";
      carregarConversas();
    }
    if (acao === "nova") {
      $("#entrada").value = ""; ajustarAltura(); E.anexos = []; desenharAnexos();
    }
    $$(".msg.ultima").forEach((m) => m.classList.remove("ultima"));
    // mensagem da pessoa aparece na hora
    if (acao === "nova") {
      const tmp = { papel: "user", conteudo: texto, anexos: anexos.map((a) => ({ tipo: a.tipo === "imagem" ? "imagem" : "texto", nome: a.nome, dados: a.dados, mime: a.mime })) };
      $("#mensagens").appendChild(elementoMensagem(tmp, false));
    }
    const div = elementoMensagem({ papel: "assistant", conteudo: "" }, true);
    $("#mensagens").appendChild(div);
    const gema = $(".gema", div); gema.classList.add("pensando");
    const elTexto = $(".texto", div); elTexto.classList.add("cursor");
    rolarFim(true);
    definirGerando(true);

    let textoTotal = "", pens = "", agendado = false, falado = 0, terminado = false;
    const desenhar = () => { agendado = false; elTexto.innerHTML = window.Markdown.render(textoTotal); elTexto.classList.toggle("cursor", !terminado); rolarFim(); };
    const agendar = () => { if (!agendado) { agendado = true; requestAnimationFrame(desenhar); } };
    const falarAoVivo = E.vozAtiva || E.ajustes.falar_respostas;
    const falarPedaco = (fim) => {
      if (!falarAoVivo) return;
      const limpo = limparParaFala(textoTotal);
      let corte = limpo.length;
      if (!fim) {
        const resto = limpo.slice(falado);
        const m = [...resto.matchAll(/[.!?…:;\n](\s|$)/g)].pop();
        if (!m || m.index < 30) return;
        corte = falado + m.index + 1;
      }
      const trecho = limpo.slice(falado, corte).trim();
      falado = corte;
      if (trecho) falar(trecho);
    };

    E.controlador = new AbortController();
    try {
      const corpo = { acao, texto, mensagem_id: mensagemId, modelo: $("#modelo").value || null, canal: E.vozAtiva ? "voz" : "web" };
      if (anexos) corpo.anexos = anexos.map((a) => ({ tipo: a.tipo, nome: a.nome, dados: a.dados, texto: a.texto, mime: a.mime }));
      const r = await api(`/api/conversas/${E.conversaId}/responder`, { method: "POST", json: corpo, cru: true, signal: E.controlador.signal });
      if (!r.ok) { let m = `Erro ${r.status}`; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
      for await (const ev of lerEventos(r)) {
        if (ev.tipo === "inicio") {
          if (ev.modelo) div.dataset.modelo = ev.modelo;
        } else if (ev.tipo === "pensamento") {
          pens += ev.texto;
          const p = $(".pensamento", div); p.classList.remove("oculto");
          $("summary", p).textContent = "Pensando...";
          $(".conteudo-pens", p).textContent = pens;
        } else if (ev.tipo === "texto") {
          if (pens) $(".pensamento summary", div).textContent = "Pensamento";
          gema.classList.remove("pensando");
          textoTotal += ev.texto; agendar(); falarPedaco(false);
        } else if (ev.tipo === "desfazer_texto") {
          textoTotal = textoTotal.slice(0, textoTotal.length - ev.tamanho); agendar();
        } else if (ev.tipo === "ferramenta") {
          gema.classList.add("pensando");
          adicionarFerramenta(div, ev, false); rolarFim();
          if (E.vozAtiva) $("#voz-estado").textContent = ev.resumo;
        } else if (ev.tipo === "resultado") {
          const f = $(`.ferramenta[data-id="${CSS.escape(ev.id)}"]`, div);
          if (f) { $("summary", f).firstElementChild.outerHTML = icone("check"); $("pre", f).textContent = ev.resultado; }
        } else if (ev.tipo === "plano") {
          desenharPlano(div, ev.passos || []); rolarFim();
        } else if (ev.tipo === "permissao") {
          const card = cartaoPermissao(ev);
          $(".ferramentas", div).appendChild(card); rolarFim();
          if (E.vozAtiva) {
            $("#voz-estado").textContent = "Preciso da sua aprovação";
            $("#voz-permissao").innerHTML = ""; $("#voz-permissao").appendChild(cartaoPermissao(ev));
            falar("Preciso da sua aprovação para " + ev.resumo.toLowerCase());
          } else if (document.hidden && window.Notification && Notification.permission === "granted") {
            new Notification(`${E.nome} precisa da sua aprovação`, { body: ev.resumo });
          }
        } else if (ev.tipo === "aviso") {
          $(".avisos", div).insertAdjacentHTML("beforeend", `<div class="aviso-inline">${esc(ev.texto)}</div>`);
        } else if (ev.tipo === "titulo") {
          carregarConversas($("#busca").value.trim());
        } else if (ev.tipo === "erro") {
          $(".texto", div).insertAdjacentHTML("afterend", `<div class="erro-inline">${esc(ev.texto)}</div>`);
          if (ev.mensagem) div.dataset.id = ev.mensagem.id;
        } else if (ev.tipo === "fim") {
          if (ev.mensagem) div.dataset.id = ev.mensagem.id;
        }
      }
    } catch (e) {
      if (e.name !== "AbortError") $(".texto", div).insertAdjacentHTML("afterend", `<div class="erro-inline">${esc(e.message || String(e))}</div>`);
    } finally {
      if ($(".pensamento summary", div) && pens) $(".pensamento summary", div).textContent = "Pensamento";
      terminado = true; desenhar();
      gema.classList.remove("pensando");
      $$(".ferramenta .girando", div).forEach((g) => (g.outerHTML = icone("check")));
      definirGerando(false);
      falarPedaco(true);
      // recarrega do servidor para ficar com os ids certos (editar/regenerar)
      try { const d = await api(`/api/conversas/${E.conversaId}`); E.mensagens = d.mensagens; sincronizarIds(); } catch (e) {}
      carregarConversas($("#busca").value.trim());
      if (E.vozAtiva) aposResponderVoz(textoTotal);
    }
  }

  function sincronizarIds() {
    const els = $$("#mensagens .msg");
    if (els.length !== E.mensagens.length) { desenharMensagens(); return; }
    els.forEach((el, i) => { el.dataset.id = E.mensagens[i].id; });
  }

  function definirGerando(sim) {
    E.gerando = sim;
    const b = $("#enviar");
    b.classList.toggle("parar", sim);
    b.innerHTML = icone(sim ? "parar" : "seta");
    b.title = sim ? "Parar" : "Enviar (Enter)";
    b.setAttribute("aria-label", sim ? "Parar" : "Enviar");
    atualizarBotaoEnviar();
  }

  function parar() { if (E.controlador) E.controlador.abort(); pararFala(); }

  function atualizarBotaoEnviar() {
    $("#enviar").disabled = !E.gerando && !$("#entrada").value.trim() && !E.anexos.length;
  }

  async function acaoMensagem(ev) {
    const bp = ev.target.closest("[data-perm]");
    if (bp) return responderPermissao(bp);
    const b = ev.target.closest("[data-acao]");
    if (ev.target.classList.contains("copiar-codigo")) {
      const cod = ev.target.closest(".codigo").querySelector("code").innerText;
      copiar(cod); ev.target.textContent = "Copiado"; setTimeout(() => (ev.target.textContent = "Copiar"), 1500); return;
    }
    if (!b) return;
    const el = b.closest(".msg"); const id = el.dataset.id;
    const m = E.mensagens.find((x) => x.id === id) || { conteudo: $(".texto", el)?.innerText || $(".balao", el)?.innerText || "" };
    if (b.dataset.acao === "copiar") { copiar(m.conteudo); avisar("Copiado."); }
    if (b.dataset.acao === "falar") { pararFala(); falar(limparParaFala(m.conteudo)); }
    if (b.dataset.acao === "regenerar") {
      if (E.gerando) return;
      const idx = E.mensagens.findIndex((x) => x.id === id);
      // apaga esta resposta e as seguintes da tela; o servidor faz o mesmo
      $$("#mensagens .msg").forEach((x, i) => { if (i >= idx && idx >= 0) x.remove(); });
      if (idx >= 0 && idx < E.mensagens.length - 1) {
        // regenerar uma resposta do meio = editar a pergunta anterior com o mesmo texto
        const anterior = E.mensagens[idx - 1];
        $$("#mensagens .msg").slice(idx - 1).forEach((x) => x.remove());
        $("#mensagens").appendChild(elementoMensagem(anterior, false));
        return enviar(anterior.conteudo, { acao: "editar", mensagemId: anterior.id });
      }
      return enviar("", { acao: "regenerar" });
    }
    if (b.dataset.acao === "editar") editarMensagem(el, m);
    if (b.dataset.acao === "gostei" || b.dataset.acao === "nao-gostei") {
      if (!id || !E.mensagens.some((x) => x.id === id)) { avisar("Espere a resposta terminar."); return; }
      const valor = b.dataset.acao === "gostei" ? 1 : -1;
      const novo = m.avaliacao === valor ? 0 : valor;
      let nota = "";
      if (novo === -1) nota = prompt("O que estava errado? (opcional) O Lumen vai seguir isso nas próximas respostas.\nEx.: respostas mais curtas; não invente números; use exemplos.") || "";
      try {
        await api(`/api/mensagens/${id}/avaliar`, { method: "POST", json: { avaliacao: novo, nota } });
        m.avaliacao = novo;
        $$('[data-acao="gostei"], [data-acao="nao-gostei"]', el).forEach((x) => x.classList.toggle("marcado", false));
        if (novo) b.classList.add("marcado");
        avisar(novo === 1 ? "Obrigado! Essa vira exemplo para o treino." : novo === -1 ? (nota ? "Anotado. Vou seguir isso daqui em diante." : "Anotado.") : "Avaliação retirada.");
      } catch (e) { avisar(e.message); }
    }
  }

  function editarMensagem(el, m) {
    if (E.gerando) return;
    const caixa = el.firstElementChild;
    const original = caixa.innerHTML;
    caixa.innerHTML = `<div class="editor-msg"><textarea>${esc(m.conteudo)}</textarea><div class="linha">
      <button class="botao pequeno" data-ed="cancelar">Cancelar</button><button class="botao primario pequeno" data-ed="salvar">Enviar</button></div></div>`;
    const ta = $("textarea", caixa); ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
    caixa.onclick = (ev) => {
      const b = ev.target.closest("[data-ed]"); if (!b) return;
      ev.stopPropagation();
      if (b.dataset.ed === "cancelar") { caixa.innerHTML = original; caixa.onclick = null; return; }
      const novo = ta.value.trim(); if (!novo) return;
      const els = $$("#mensagens .msg"); const idx = els.indexOf(el);
      els.slice(idx).forEach((x) => x.remove());
      const m2 = { ...m, conteudo: novo };
      $("#mensagens").appendChild(elementoMensagem(m2, false));
      enviar(novo, { acao: "editar", mensagemId: m.id });
    };
  }

  async function copiar(t) {
    try { await navigator.clipboard.writeText(t); }
    catch (e) { const a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); document.execCommand("copy"); a.remove(); }
  }

  // ---------------- anexos ----------------
  const EXT_TEXTO = /\.(txt|md|csv|json|py|js|ts|html|css|xml|ya?ml|sql|log|ini|toml|java|c|cpp|h|cs|go|rs|php|rb|sh|bat|ofx|tsv)$/i;

  function lerArquivo(arq) {
    return new Promise((ok, falha) => {
      const r = new FileReader();
      r.onerror = () => falha(r.error);
      if (arq.type.startsWith("image/")) {
        r.onload = () => reduzirImagem(r.result).then((d) => ok({ tipo: "imagem", nome: arq.name || "imagem.png", mime: "image/jpeg", dados: d, previa: "data:image/jpeg;base64," + d }));
        r.readAsDataURL(arq);
      } else if (/\.pdf$/i.test(arq.name) || arq.type === "application/pdf") {
        r.onload = () => ok({ tipo: "pdf", nome: arq.name, dados: r.result.split(",")[1] });
        r.readAsDataURL(arq);
      } else if (EXT_TEXTO.test(arq.name) || arq.type.startsWith("text/") || !arq.type) {
        r.onload = () => ok({ tipo: "texto", nome: arq.name, texto: r.result });
        r.readAsText(arq);
      } else falha(new Error(`Não sei ler arquivos do tipo ${arq.type || arq.name}.`));
    });
  }

  function reduzirImagem(dataUrl, max = 1600) {
    return new Promise((ok) => {
      const img = new Image();
      img.onload = () => {
        const f = Math.min(1, max / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * f); c.height = Math.round(img.height * f);
        const ctx = c.getContext("2d"); ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
        ctx.drawImage(img, 0, 0, c.width, c.height);
        ok(c.toDataURL("image/jpeg", 0.9).split(",")[1]);
      };
      img.onerror = () => ok(dataUrl.split(",")[1]);
      img.src = dataUrl;
    });
  }

  async function adicionarArquivos(lista) {
    for (const arq of lista) {
      if (arq.size > 12 * 1024 * 1024) { avisar(`${arq.name}: grande demais (máximo 12 MB).`); continue; }
      try { E.anexos.push(await lerArquivo(arq)); } catch (e) { avisar(e.message); }
    }
    desenharAnexos();
  }

  function desenharAnexos() {
    $("#anexos").innerHTML = E.anexos.map((a, i) => `<div class="anexo">${a.previa ? `<img src="${a.previa}" alt="">` : icone("clipe")}<span>${esc(a.nome)}</span><button data-remover="${i}" aria-label="Remover anexo">×</button></div>`).join("");
    atualizarBotaoEnviar();
  }

  // ---------------- voz ----------------
  const Reconhecimento = window.SpeechRecognition || window.webkitSpeechRecognition;
  let ditado = null, filaFala = 0;

  function limparParaFala(t) {
    return (t || "")
      .replace(/```[\s\S]*?(```|$)/g, " (trecho de código na tela) ")
      .replace(/`([^`]+)`/g, "$1")
      .replace(/!\[[^\]]*\]\([^)]*\)/g, "")
      .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
      .replace(/https?:\/\/\S+/g, "")
      .replace(/^\s*\|.*\|\s*$/gm, "")
      .replace(/^#{1,6}\s*/gm, "").replace(/[*_~>#|]/g, "")
      .replace(/^\s*[-+]\s+/gm, "")
      .replace(/\n{2,}/g, ".\n").replace(/\s+\./g, ".");
  }

  function escolherVoz() {
    const vozes = speechSynthesis.getVoices();
    return vozes.find((v) => v.name === E.ajustes.voz) || vozes.find((v) => /pt[-_]BR/i.test(v.lang) && /natural|online|neural|google/i.test(v.name))
      || vozes.find((v) => /pt[-_]BR/i.test(v.lang)) || vozes.find((v) => /^pt/i.test(v.lang)) || null;
  }

  function falar(texto, aoTerminar) {
    if (!("speechSynthesis" in window) || !texto.trim()) { aoTerminar && aoTerminar(); return; }
    const voz = escolherVoz();
    const partes = texto.match(/[^.!?\n]{1,220}([.!?\n]+|$)/g) || [texto];
    partes.forEach((p, i) => {
      const u = new SpeechSynthesisUtterance(p.trim());
      if (voz) u.voice = voz;
      u.lang = voz ? voz.lang : "pt-BR"; u.rate = 1.02; u.pitch = 0.92;
      u.onstart = () => { filaFala++; definirGemaVoz("falando"); };
      u.onend = u.onerror = () => {
        filaFala = Math.max(0, filaFala - 1);
        if (!speechSynthesis.speaking && !speechSynthesis.pending) { definirGemaVoz(""); if (i === partes.length - 1 && aoTerminar) aoTerminar(); E.aoFimFala && E.aoFimFala(); }
      };
      speechSynthesis.speak(u);
    });
  }

  function pararFala() { if ("speechSynthesis" in window) speechSynthesis.cancel(); filaFala = 0; definirGemaVoz(""); }

  function definirGemaVoz(classe) {
    for (const g of [$("#gema-voz"), $("#gema-grande")]) { g.classList.remove("falando", "ouvindo", "pensando"); if (classe) g.classList.add(classe); }
  }

  function alternarDitado() {
    if (!Reconhecimento) { avisar("Seu navegador não reconhece voz. Use Chrome ou Edge."); return; }
    if (ditado) { ditado.stop(); return; }
    ditado = new Reconhecimento();
    ditado.lang = "pt-BR"; ditado.interimResults = true; ditado.continuous = true;
    const base = $("#entrada").value ? $("#entrada").value.trimEnd() + " " : "";
    ditado.onresult = (ev) => {
      let t = "";
      for (const r of ev.results) t += r[0].transcript;
      $("#entrada").value = base + t; ajustarAltura(); atualizarBotaoEnviar();
    };
    ditado.onend = () => { ditado = null; $("#microfone").classList.remove("ativo"); };
    ditado.onerror = (e) => { if (e.error === "not-allowed") avisar("Permita o uso do microfone no navegador."); };
    ditado.start();
    $("#microfone").classList.add("ativo");
  }

  // modo conversa: ouvir -> responder -> falar -> ouvir
  let escuta = null;
  function abrirModoVoz() {
    if (!Reconhecimento) { avisar("Seu navegador não reconhece voz. Use Chrome ou Edge."); return; }
    E.vozAtiva = true; E.vozPausada = false;
    $("#modo-voz").classList.remove("oculto");
    $("#voz-pausar").textContent = "Pausar";
    $("#voz-transcricao").textContent = "";
    ouvir();
  }

  function fecharModoVoz() {
    E.vozAtiva = false; E.aoFimFala = null;
    if (escuta) { escuta.onend = null; escuta.abort(); escuta = null; }
    pararFala();
    $("#modo-voz").classList.add("oculto");
  }

  function ouvir() {
    if (!E.vozAtiva || E.vozPausada || E.gerando) return;
    E.aoFimFala = null;
    escuta = new Reconhecimento();
    escuta.lang = "pt-BR"; escuta.interimResults = true; escuta.continuous = false;
    let final = "";
    escuta.onstart = () => { $("#voz-estado").textContent = "Ouvindo..."; definirGemaVoz("ouvindo"); };
    escuta.onresult = (ev) => {
      let t = ""; final = "";
      for (const r of ev.results) { t += r[0].transcript; if (r.isFinal) final += r[0].transcript; }
      $("#voz-transcricao").textContent = t;
    };
    escuta.onerror = (e) => { if (e.error === "not-allowed") { avisar("Permita o uso do microfone."); fecharModoVoz(); } };
    escuta.onend = () => {
      escuta = null;
      if (!E.vozAtiva) return;
      if (final.trim()) {
        if (/^(tchau|até logo|encerrar|sair)[.!]?$/i.test(final.trim())) { falar("Até logo."); fecharModoVoz(); return; }
        $("#voz-estado").textContent = "Pensando..."; definirGemaVoz("pensando");
        enviar(final.trim());
      } else setTimeout(ouvir, 250);
    };
    escuta.start();
  }

  function aposResponderVoz(texto) {
    if (!E.vozAtiva) return;
    $("#voz-transcricao").textContent = limparParaFala(texto).slice(0, 400);
    $("#voz-permissao").innerHTML = "";
    $("#voz-estado").textContent = "Falando...";
    const continuar = () => { if (E.vozAtiva) setTimeout(ouvir, 300); };
    if (speechSynthesis.speaking || speechSynthesis.pending) E.aoFimFala = continuar; else continuar();
  }

  // ---------------- ajustes ----------------
  async function abrirAjustes(aba = "geral") {
    const a = E.ajustes;
    $("#a-nome").value = a.nome_usuario || "";
    $("#a-instrucoes").value = a.instrucoes || "";
    $("#a-temperatura").value = a.temperatura; $("#a-temp-valor").textContent = a.temperatura;
    $("#a-pensar").checked = !!a.pensar;
    $("#a-economia").value = a.economia || "";
    $("#f-web").checked = !!a.ferramenta_web; $("#f-memoria").checked = !!a.ferramenta_memoria; $("#f-codigo").checked = !!a.ferramenta_codigo;
    $("#f-aprender").checked = !!a.aprender_sozinho; $("#f-texto").checked = !!a.ferramentas_por_texto; $("#f-lembretes").checked = !!a.ferramenta_lembretes;
    $("#v-falar").checked = !!a.falar_respostas;
    trocarAba(aba);
    $("#ajustes").showModal();
  }

  function trocarAba(aba) {
    $$("#abas button").forEach((b) => b.classList.toggle("ativa", b.dataset.aba === aba));
    $$("[data-painel]").forEach((p) => p.classList.toggle("oculto", p.dataset.painel !== aba));
    ({ modelos: painelModelos, memoria: painelMemoria, conhecimento: painelDocs, voz: painelVoz, conectar: painelConectar,
       computador: painelComputador, celular: painelCelular, lembretes: painelLembretes,
       habilidades: painelHabilidades, treinar: painelTreinar }[aba] || (() => {}))();
  }

  let salvarT = null;
  function salvarAjuste(campos) {
    Object.assign(E.ajustes, campos);
    clearTimeout(salvarT);
    salvarT = setTimeout(async () => {
      E.ajustes = await api("/api/ajustes", { method: "PUT", json: E.ajustes });
      const n = (E.ajustes.nome_usuario || "").trim();
      $("#nome-usuario").textContent = n || "Ajustes"; $("#avatar").textContent = n ? n[0].toUpperCase() : "?";
      if (!E.conversaId) mostrarVazio();
    }, 400);
  }

  async function painelModelos() {
    const d = await api("/api/modelos");
    $("#m-info").innerHTML = `O modelo é o "cérebro" do ${esc(E.nome)}. Todos são abertos, rodam no seu computador e não precisam de chave. Seu computador tem <b>${d.ram_gb} GB</b> de memória${d.gpu_gb ? ` e placa de vídeo com <b>${d.gpu_gb} GB</b> (modelos que cabem nela rodam rápido e frio)` : " e nenhuma placa de vídeo NVIDIA (os modelos rodam no processador)"}.`;
    const erro = $("#m-erro"); erro.classList.toggle("oculto", !d.erro); erro.textContent = d.erro || "";
    const padrao = E.ajustes.modelo || "";
    const SELOS = { tools: "ferramentas", vision: "enxerga imagens", thinking: "pensa", embedding: "busca" };
    const rapido = E.ajustes.modelo_rapido || "";
    $("#m-rapido").innerHTML = '<option value="">Automático (o menor instalado)</option>' + d.instalados.map((m) => `<option value="${esc(m.nome)}">${esc(m.nome)}</option>`).join("");
    $("#m-rapido").value = d.instalados.some((m) => m.nome === rapido) ? rapido : "";
    $("#m-instalados").innerHTML = d.instalados.length ? d.instalados.map((m) => `<div class="item"><div class="txt"><b>${esc(m.nome)}</b>${m.nome === padrao ? '<span class="selo">padrão</span>' : ""}${(m.capacidades || []).filter((c) => SELOS[c]).map((c) => `<span class="selo cinza">${SELOS[c]}</span>`).join("")}
      <small>${[m.parametros, m.tamanho ? (m.tamanho / 1e9).toFixed(1) + " GB" : ""].filter(Boolean).join(" · ")}</small></div>
      ${m.nome === padrao ? "" : `<button class="botao pequeno" data-usar="${esc(m.nome)}">Usar como padrão</button>`}</div>`).join("")
      : `<div class="item"><div class="txt"><small>Nenhum modelo ainda.</small></div></div>`;
    const inst = new Set(d.instalados.map((m) => m.nome));
    $("#m-sugeridos").innerHTML = d.sugeridos.map((m) => `<div class="item" data-modelo="${esc(m.nome)}"><div class="txt"><b>${esc(m.nome)}</b>${m.nome === d.recomendado.nome ? '<span class="selo">recomendado para você</span>' : ""}
      <small>${esc(m.descricao)} Precisa de uns ${m.ram} GB de memória.</small><div class="barra oculto"><i></i></div></div>
      ${inst.has(m.nome) ? '<span class="selo">instalado</span>' : `<button class="botao pequeno" data-baixar="${esc(m.nome)}">Baixar</button>`}</div>`).join("");
  }

  async function baixarModelo(nome, item) {
    const barra = item ? $(".barra", item) : null, info = item ? $("small", item) : null;
    barra && barra.classList.remove("oculto");
    avisar(`Baixando ${nome}. Pode levar alguns minutos.`, 4000);
    try {
      const r = await api("/api/modelos/baixar", { method: "POST", json: { nome }, cru: true });
      for await (const p of lerEventos(r)) {
        if (p.erro) throw new Error(p.erro);
        if (barra && p.porcentagem != null) $("i", barra).style.width = p.porcentagem + "%";
        if (info) info.textContent = `${p.status}${p.porcentagem != null ? " " + p.porcentagem + "%" : ""}`;
      }
      avisar(`${nome} pronto para usar.`);
      await carregarEstado();
      if ($("#ajustes").open) painelModelos();
    } catch (e) { avisar("Falhou: " + e.message, 5000); if (info) info.textContent = "Falhou: " + e.message; }
  }

  async function painelComputador() {
    const a = E.ajustes;
    $("#pc-ligar").checked = !!a.computador; $("#pc-autonomo").checked = !!a.modo_autonomo; $("#pc-notificar").checked = !!a.notificar_computador;
    $("#pc-pastas").value = (a.pastas_permitidas || []).join("\n");
    const lib = a.ferramentas_liberadas || [];
    $("#pc-liberadas").innerHTML = lib.length ? lib.map((n) => `<div class="item"><div class="txt">${esc(n)}</div><button class="botao pequeno" data-tirar="${esc(n)}">Voltar a perguntar</button></div>`).join("")
      : `<div class="item"><div class="txt"><small>Nenhuma. Toda ação pede aprovação.</small></div></div>`;
    try {
      const c = await api("/api/computador");
      const caixa = $("#pc-ponte");
      if (c.modo === "ponte") {
        caixa.classList.toggle("oculto", false);
        const k = await api("/api/chave");
        const base = k.url_base.replace(/\/v1$/, "");
        caixa.innerHTML = (c.ponte.conectada
          ? `<b>Ponte conectada:</b> ${esc(c.ponte.info.nome || "")} (${esc(c.sistema)}). O Lumen roda em outra máquina e cuida deste computador por ela.`
          : `<b>Nenhum computador conectado.</b> Este Lumen roda em outra máquina. Para ele cuidar do seu computador, rode nele, dentro da pasta lumen:`)
          + (c.ponte.conectada ? "" : `<pre class="exemplo" style="margin-top:8px">python ponte.py --servidor ${esc(base)} --chave SUA_CHAVE</pre>No Windows, edite e dê dois cliques em <code>iniciar-ponte.bat</code>.`);
      } else caixa.classList.toggle("oculto", true);
      $("#pc-sistema").textContent = c.sistema ? `${c.sistema} · pasta pessoal ${c.pasta}` : "Conecte a ponte para ver qual é o sistema.";
      $("#pc-pastas-campo").classList.toggle("oculto", c.modo === "ponte");
      if (c.modo === "ponte" && c.ponte.info.pastas) $("#pc-sistema").textContent += ` · pastas liberadas pela ponte: ${c.ponte.info.pastas}${c.ponte.info.somente_leitura === "True" ? " (somente leitura)" : ""}`;
      $("#pc-pastas").placeholder = c.pasta;
      $("#pc-info").textContent = c.info;
    } catch (e) { $("#pc-info").textContent = e.message; }
  }

  async function painelCelular() {
    const [t, k, c] = await Promise.all([api("/api/telegram"), api("/api/chave"), api("/api/computador")]);
    $("#tg-codigo").textContent = t.codigo;
    const est = $("#tg-estado");
    est.innerHTML = !t.configurado ? "Telegram ainda não conectado."
      : t.erro ? `Problema: ${esc(t.erro)}`
      : `Conectado como <b>@${esc(t.bot || "seu bot")}</b> · ${t.pareados} celular(es) pareado(s).`;
    $("#at-url").value = k.url_atalho;
    const ip = (c.info.match(/IP na rede local: ([\d.]+)/) || [])[1];
    $("#cel-url").textContent = `http://${ip || "IP-DESTE-COMPUTADOR"}:${location.port || 7860}`;
  }

  async function painelLembretes() {
    const lista = await api("/api/lembretes");
    $("#lb-lista").innerHTML = lista.length ? lista.map((l) => `<div class="item"><div class="txt">${esc(l.texto)}<small>${esc(l.descricao.replace(/^\[[^\]]+\]\s*/, "").split(":")[0])}</small></div>
      <button class="botao-icone" data-cancelar="${l.id}" aria-label="Cancelar">${icone("lixo")}</button></div>`).join("")
      : `<div class="item"><div class="txt"><small>Nada agendado.</small></div></div>`;
    const n = window.Notification ? Notification.permission : "denied";
    $("#lb-notif").textContent = n === "granted" ? "Ativado" : n === "denied" ? "Bloqueado no navegador" : "Ativar";
    $("#lb-notif").disabled = n !== "default";
  }

  async function painelHabilidades() {
    const lista = await api("/api/habilidades");
    $("#hab-lista").innerHTML = lista.map((h) => `<div class="item" style="flex-wrap:wrap"><div class="txt"><b>${esc(h.nome)}</b>${h.propria ? '<span class="selo">sua</span>' : '<span class="selo cinza">do Lumen</span>'}
      <small>${esc(h.descricao)}</small><div class="hab-texto oculto">${esc(h.texto)}</div></div>
      <button class="botao pequeno" data-hab-ver="${esc(h.nome)}">Ver</button>
      <button class="botao pequeno" data-hab-editar="${esc(h.nome)}">${h.propria ? "Editar" : "Personalizar"}</button>
      ${h.propria ? `<button class="botao-icone" data-hab-apagar="${esc(h.nome)}" aria-label="Apagar">${icone("lixo")}</button>` : ""}</div>`).join("");
    E.habilidades = lista;
  }

  async function painelTreinar() {
    const t = await api("/api/treino");
    $("#tr-contagem").textContent = `${t.aprovadas} resposta(s) com 👍 · ${t.reprovadas} com 👎`;
  }

  function ouvirAvisos() {
    if (!window.EventSource) return;
    const k = chave();
    const es = new EventSource("/api/eventos" + (k ? `?chave=${encodeURIComponent(k)}` : ""));
    es.onmessage = (m) => {
      let ev; try { ev = JSON.parse(m.data); } catch (e) { return; }
      if (ev.tipo !== "aviso") return;
      avisar(`${ev.titulo}: ${ev.texto}`.slice(0, 180), 8000);
      if (window.Notification && Notification.permission === "granted") new Notification(ev.titulo, { body: ev.texto.slice(0, 300), icon: "/static/icone.svg" });
      if (E.ajustes.falar_respostas || E.vozAtiva) falar(limparParaFala(`${ev.titulo.replace(/[^\p{L}\p{N} ]/gu, "")}. ${ev.texto}`).slice(0, 400));
      if (ev.conversa_id) carregarConversas($("#busca").value.trim());
    };
  }

  async function painelMemoria() {
    const lista = await api("/api/memorias");
    $("#mem-lista").innerHTML = lista.length ? lista.map((m) => `<div class="item"><div class="txt">${esc(m.texto)}<small>${new Date(m.criada * 1000).toLocaleDateString("pt-BR")}</small></div>
      <button class="botao-icone" data-apagar-mem="${m.id}" aria-label="Apagar">${icone("lixo")}</button></div>`).join("")
      : `<div class="item"><div class="txt"><small>Nada guardado ainda.</small></div></div>`;
  }

  async function painelDocs() {
    const lista = await api("/api/documentos");
    $("#doc-lista").innerHTML = lista.length ? lista.map((d) => `<div class="item"><div class="txt"><b>${esc(d.nome)}</b><small>${d.caracteres.toLocaleString("pt-BR")} caracteres</small></div>
      <button class="botao-icone" data-apagar-doc="${d.id}" aria-label="Apagar">${icone("lixo")}</button></div>`).join("")
      : `<div class="item"><div class="txt"><small>Nenhum documento ainda.</small></div></div>`;
  }

  function painelVoz() {
    if (!("speechSynthesis" in window)) { $("#v-ajuda").textContent = "Seu navegador não tem leitura em voz alta."; return; }
    const preencher = () => {
      const vozes = speechSynthesis.getVoices().slice().sort((a, b) => (/^pt/i.test(b.lang) - /^pt/i.test(a.lang)) || a.name.localeCompare(b.name));
      $("#v-voz").innerHTML = '<option value="">Automática (melhor voz em português)</option>' + vozes.map((v) => `<option value="${esc(v.name)}">${esc(v.name)} (${esc(v.lang)})</option>`).join("");
      $("#v-voz").value = E.ajustes.voz || "";
    };
    preencher(); speechSynthesis.onvoiceschanged = preencher;
  }

  async function painelConectar() {
    const d = await api("/api/chave");
    $("#c-url").value = d.url_base; $("#c-chave").value = d.chave;
    $("#c-ex-python").textContent = `# pip install openai
from openai import OpenAI

lumen = OpenAI(base_url="${d.url_base}", api_key="SUA_CHAVE")
r = lumen.chat.completions.create(
    model="lumen",
    messages=[{"role": "user", "content": "Resuma meus gastos do mês: ..."}],
)
print(r.choices[0].message.content)`;
    $("#c-ex-js").textContent = `const r = await fetch("${d.url_base}/chat/completions", {
  method: "POST",
  headers: { "Content-Type": "application/json", Authorization: "Bearer SUA_CHAVE" },
  body: JSON.stringify({ model: "lumen", messages: [{ role: "user", content: "Olá!" }] }),
});
console.log((await r.json()).choices[0].message.content);`;
    $("#c-ex-claude").textContent = `export ANTHROPIC_BASE_URL=${d.url_base.replace(/\/v1$/, "")}
export ANTHROPIC_AUTH_TOKEN=SUA_CHAVE
export CLAUDE_CODE_MAX_CONTEXT_TOKENS=32768
claude --model lumen`;
    $("#c-ex-curl").textContent = `curl ${d.url_base}/chat/completions \\
  -H "Authorization: Bearer SUA_CHAVE" -H "Content-Type: application/json" \\
  -d '{"model":"lumen","messages":[{"role":"user","content":"Olá!"}]}'`;
  }

  // ---------------- tema, lateral, altura ----------------
  function atualizarIconeTema() { $("#trocar-tema").innerHTML = icone(document.documentElement.dataset.tema === "claro" ? "lua" : "sol"); }
  function trocarTema() {
    const novo = document.documentElement.dataset.tema === "claro" ? "escuro" : "claro";
    document.documentElement.dataset.tema = novo;
    try { localStorage.setItem("lumen_tema", novo); } catch (e) {}
    atualizarIconeTema();
  }
  function fecharLateralCelular() { if (window.innerWidth <= 820) document.body.classList.remove("lateral-aberta"); }
  function alternarLateral() {
    if (window.innerWidth <= 820) document.body.classList.toggle("lateral-aberta");
    else document.body.classList.toggle("lateral-fechada");
    $("#abrir-lateral").classList.toggle("oculto", window.innerWidth > 820 && !document.body.classList.contains("lateral-fechada"));
  }
  function ajustarAltura() { const t = $("#entrada"); t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, 240) + "px"; }

  // ---------------- eventos ----------------
  function ligarEventos() {
    const entrada = $("#entrada");
    entrada.addEventListener("input", () => { ajustarAltura(); atualizarBotaoEnviar(); });
    entrada.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing && window.innerWidth > 820) { e.preventDefault(); if (!E.gerando) enviar(); }
    });
    entrada.addEventListener("paste", (e) => {
      const arqs = [...(e.clipboardData?.files || [])];
      if (arqs.length) { e.preventDefault(); adicionarArquivos(arqs); }
    });
    $("#enviar").onclick = () => (E.gerando ? parar() : enviar());
    $("#nova-conversa").onclick = novaConversa;
    $("#projeto").onclick = escolherProjeto;
    $("#lista-conversas").onclick = acaoLista;
    $("#mensagens").onclick = acaoMensagem;
    $("#sugestoes").onclick = (e) => { const b = e.target.closest("[data-texto]"); if (b) enviar(b.dataset.texto); };
    $("#aviso-motor").onclick = async (e) => {
      const a = e.target.closest("[data-acao]")?.dataset.acao;
      if (a === "recarregar") { await carregarEstado(); if (E.estado?.motor_ok) avisar("Conectado."); }
      if (a === "baixar-recomendado") { e.target.disabled = true; e.target.textContent = "Baixando..."; await baixarModelo(E.estado.recomendado.nome); }
      if (a === "abrir-modelos") abrirAjustes("modelos");
    };
    let buscaT;
    $("#busca").oninput = (e) => { clearTimeout(buscaT); buscaT = setTimeout(() => carregarConversas(e.target.value.trim()), 250); };
    $("#modelo").onchange = (e) => salvarAjuste({ modelo: e.target.value });
    $("#trocar-tema").onclick = trocarTema;
    $("#fechar-lateral").onclick = alternarLateral;
    $("#abrir-lateral").onclick = alternarLateral;
    $("#abrir-lateral").classList.toggle("oculto", window.innerWidth > 820);
    $("#sombra-lateral").onclick = fecharLateralCelular;
    $("#exportar").onclick = async () => {
      if (!E.conversaId) { avisar("Abra uma conversa primeiro."); return; }
      const r = await api(`/api/conversas/${E.conversaId}/exportar`, { cru: true });
      const url = URL.createObjectURL(await r.blob());
      const a = document.createElement("a"); a.href = url;
      a.download = (r.headers.get("content-disposition") || "").match(/filename="([^"]+)"/)?.[1] || "conversa.md";
      a.click(); URL.revokeObjectURL(url);
    };
    // anexos
    $("#anexar").onclick = () => $("#arquivo").click();
    $("#arquivo").onchange = (e) => { adicionarArquivos([...e.target.files]); e.target.value = ""; };
    $("#anexos").onclick = (e) => { const b = e.target.closest("[data-remover]"); if (b) { E.anexos.splice(+b.dataset.remover, 1); desenharAnexos(); } };
    const caixa = $("#caixa");
    document.addEventListener("dragover", (e) => { e.preventDefault(); caixa.classList.add("arrastando"); });
    document.addEventListener("dragleave", (e) => { if (!e.relatedTarget) caixa.classList.remove("arrastando"); });
    document.addEventListener("drop", (e) => { e.preventDefault(); caixa.classList.remove("arrastando"); if (e.dataTransfer?.files?.length) adicionarArquivos([...e.dataTransfer.files]); });
    // voz
    $("#microfone").onclick = alternarDitado;
    $("#abrir-voz").onclick = abrirModoVoz;
    $("#voz-sair").onclick = fecharModoVoz;
    $("#voz-pausar").onclick = () => {
      E.vozPausada = !E.vozPausada;
      $("#voz-pausar").textContent = E.vozPausada ? "Continuar" : "Pausar";
      if (E.vozPausada) { if (escuta) { escuta.onend = null; escuta.abort(); escuta = null; } pararFala(); $("#voz-estado").textContent = "Em pausa"; }
      else ouvir();
    };
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && E.vozAtiva) fecharModoVoz();
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && e.key.toLowerCase() === "o") { e.preventDefault(); novaConversa(); }
    });
    // ajustes
    $("#abrir-ajustes").onclick = () => abrirAjustes();
    $("#fechar-ajustes").onclick = () => $("#ajustes").close();
    $("#ajustes").addEventListener("click", (e) => { if (e.target === $("#ajustes")) $("#ajustes").close(); });
    $("#abas").onclick = (e) => { const b = e.target.closest("[data-aba]"); if (b) trocarAba(b.dataset.aba); };
    $("#a-nome").oninput = (e) => salvarAjuste({ nome_usuario: e.target.value });
    $("#a-instrucoes").oninput = (e) => salvarAjuste({ instrucoes: e.target.value });
    $("#a-temperatura").oninput = (e) => { $("#a-temp-valor").textContent = e.target.value; salvarAjuste({ temperatura: parseFloat(e.target.value) }); };
    $("#a-pensar").onchange = (e) => salvarAjuste({ pensar: e.target.checked });
    $("#a-economia").onchange = (e) => salvarAjuste({ economia: e.target.value });
    $("#f-web").onchange = (e) => salvarAjuste({ ferramenta_web: e.target.checked });
    $("#f-memoria").onchange = (e) => salvarAjuste({ ferramenta_memoria: e.target.checked });
    $("#f-codigo").onchange = (e) => {
      if (e.target.checked && !confirm("Permitir que o Lumen rode código Python no seu computador?")) { e.target.checked = false; return; }
      salvarAjuste({ ferramenta_codigo: e.target.checked });
    };
    $("#v-falar").onchange = (e) => salvarAjuste({ falar_respostas: e.target.checked });
    $("#f-aprender").onchange = (e) => salvarAjuste({ aprender_sozinho: e.target.checked });
    $("#f-texto").onchange = (e) => salvarAjuste({ ferramentas_por_texto: e.target.checked });
    $("#f-lembretes").onchange = (e) => salvarAjuste({ ferramenta_lembretes: e.target.checked });
    $("#m-rapido").onchange = (e) => salvarAjuste({ modelo_rapido: e.target.value });
    $("#voz-permissao").onclick = (e) => { const b = e.target.closest("[data-perm]"); if (b) responderPermissao(b); };
    // computador
    $("#pc-ligar").onchange = (e) => salvarAjuste({ computador: e.target.checked });
    $("#pc-autonomo").onchange = (e) => {
      if (e.target.checked && !confirm("No modo autônomo, o Lumen move arquivos, abre programas e roda comandos SEM perguntar. Um erro do modelo ou um texto malicioso da internet pode causar estragos. Ligar mesmo assim?")) { e.target.checked = false; return; }
      salvarAjuste({ modo_autonomo: e.target.checked });
    };
    $("#pc-notificar").onchange = (e) => salvarAjuste({ notificar_computador: e.target.checked });
    $("#pc-pastas").oninput = (e) => salvarAjuste({ pastas_permitidas: e.target.value.split("\n").map((x) => x.trim()).filter(Boolean) });
    $("#pc-liberadas").onclick = (e) => {
      const b = e.target.closest("[data-tirar]"); if (!b) return;
      salvarAjuste({ ferramentas_liberadas: (E.ajustes.ferramentas_liberadas || []).filter((n) => n !== b.dataset.tirar) });
      setTimeout(painelComputador, 500);
    };
    // celular
    $("#tg-salvar").onclick = async () => {
      const token = $("#tg-token").value.trim(); if (!token) return;
      $("#tg-salvar").disabled = true;
      try { await api("/api/telegram", { method: "PUT", json: { token } }); $("#tg-token").value = ""; avisar("Telegram conectado. Agora mande o código para o seu bot."); }
      catch (e) { avisar(e.message, 6000); }
      $("#tg-salvar").disabled = false; painelCelular();
    };
    $("#tg-novo").onclick = async () => { await api("/api/telegram/codigo", { method: "POST" }); painelCelular(); };
    $("#tg-desparear").onclick = async () => { if (confirm("Desparear todos os celulares do Telegram?")) { await api("/api/telegram/pareados", { method: "DELETE" }); painelCelular(); } };
    $("#tg-desligar").onclick = async () => { if (confirm("Desligar o Telegram e apagar o token?")) { await api("/api/telegram", { method: "PUT", json: { token: "" } }); painelCelular(); } };
    // lembretes
    $("#lb-criar").onclick = async () => {
      const texto = $("#lb-texto").value.trim(), quando = $("#lb-quando").value.trim();
      if (!texto || !quando) { avisar("Diga o quê e quando."); return; }
      try {
        const l = await api("/api/lembretes", { method: "POST", json: { texto, quando, repetir: $("#lb-repetir").value, tipo: $("#lb-tipo").value } });
        avisar("Agendado: " + l.descricao.replace(/^\[[^\]]+\]\s*/, ""), 5000);
        $("#lb-texto").value = ""; $("#lb-quando").value = ""; painelLembretes();
      } catch (e) { avisar(e.message, 6000); }
    };
    $("#lb-lista").onclick = async (e) => { const b = e.target.closest("[data-cancelar]"); if (b) { await api(`/api/lembretes/${b.dataset.cancelar}`, { method: "DELETE" }); painelLembretes(); } };
    $("#hab-lista").onclick = async (e) => {
      const ver = e.target.closest("[data-hab-ver]"), ed = e.target.closest("[data-hab-editar]"), ap = e.target.closest("[data-hab-apagar]");
      if (ver) { const t = $(".hab-texto", ver.closest(".item")); t.classList.toggle("oculto"); ver.textContent = t.classList.contains("oculto") ? "Ver" : "Esconder"; }
      if (ed) {
        const h = E.habilidades.find((x) => x.nome === ed.dataset.habEditar);
        $("#hab-nome").value = h.nome; $("#hab-desc").value = h.descricao; $("#hab-gatilhos").value = h.gatilhos.join(", "); $("#hab-texto").value = h.texto;
        $("#hab-titulo-form").textContent = h.propria ? `Editando: ${h.nome}` : `Personalizando: ${h.nome} (cria uma cópia sua, que passa a valer)`;
        $("#hab-texto").focus();
      }
      if (ap && confirm(`Apagar a habilidade "${ap.dataset.habApagar}"?`)) { await api(`/api/habilidades/${encodeURIComponent(ap.dataset.habApagar)}`, { method: "DELETE" }); painelHabilidades(); }
    };
    $("#hab-salvar").onclick = async () => {
      try {
        await api("/api/habilidades", { method: "POST", json: { nome: $("#hab-nome").value, descricao: $("#hab-desc").value, gatilhos: $("#hab-gatilhos").value, texto: $("#hab-texto").value } });
        avisar("Habilidade salva."); $("#hab-limpar").click(); painelHabilidades();
      } catch (e) { avisar(e.message, 5000); }
    };
    $("#hab-limpar").onclick = () => { ["#hab-nome", "#hab-desc", "#hab-gatilhos", "#hab-texto"].forEach((x) => ($(x).value = "")); $("#hab-titulo-form").textContent = "Nova habilidade"; };
    $("#tr-baixar").onclick = async () => {
      const r = await api("/api/treino/exportar", { cru: true });
      const texto = await r.text();
      if (!texto.trim()) { avisar("Ainda não há respostas com 👍."); return; }
      const url = URL.createObjectURL(new Blob([texto], { type: "application/jsonl" }));
      const a = document.createElement("a"); a.href = url; a.download = "lumen_treino.jsonl"; a.click(); URL.revokeObjectURL(url);
    };
    $("#lb-notif").onclick = async () => { if (window.Notification) await Notification.requestPermission(); painelLembretes(); };
    $("#v-voz").onchange = (e) => salvarAjuste({ voz: e.target.value });
    $("#v-testar").onclick = () => { pararFala(); falar(`Olá${E.ajustes.nome_usuario ? ", " + E.ajustes.nome_usuario : ""}. Eu sou o ${E.nome}. É assim que eu falo.`); };
    $("#m-instalados").onclick = (e) => { const b = e.target.closest("[data-usar]"); if (b) { salvarAjuste({ modelo: b.dataset.usar }); setTimeout(() => { preencherModelos(); painelModelos(); }, 500); } };
    $("#m-sugeridos").onclick = (e) => { const b = e.target.closest("[data-baixar]"); if (b) { b.disabled = true; baixarModelo(b.dataset.baixar, b.closest(".item")); } };
    $("#m-baixar-outro").onclick = () => { const n = $("#m-outro").value.trim(); if (n) baixarModelo(n, null); };
    $("#mem-adicionar").onclick = async () => {
      const t = $("#mem-nova").value.trim(); if (!t) return;
      await api("/api/memorias", { method: "POST", json: { texto: t } }); $("#mem-nova").value = ""; painelMemoria();
    };
    $("#mem-nova").onkeydown = (e) => { if (e.key === "Enter") $("#mem-adicionar").click(); };
    $("#mem-lista").onclick = async (e) => { const b = e.target.closest("[data-apagar-mem]"); if (b) { await api(`/api/memorias/${b.dataset.apagarMem}`, { method: "DELETE" }); painelMemoria(); } };
    $("#doc-enviar").onclick = () => $("#doc-arquivo").click();
    $("#doc-arquivo").onchange = async (e) => {
      for (const arq of e.target.files) {
        try {
          const a = await lerArquivo(arq);
          await api("/api/documentos", { method: "POST", json: { nome: a.nome, texto: a.texto, dados: a.dados, tipo: a.tipo } });
          avisar(`${arq.name} adicionado.`);
        } catch (err) { avisar(`${arq.name}: ${err.message}`); }
      }
      e.target.value = ""; painelDocs();
    };
    $("#doc-lista").onclick = async (e) => { const b = e.target.closest("[data-apagar-doc]"); if (b) { await api(`/api/documentos/${b.dataset.apagarDoc}`, { method: "DELETE" }); painelDocs(); } };
    $("#c-mostrar").onclick = () => { const c = $("#c-chave"); c.type = c.type === "password" ? "text" : "password"; $("#c-mostrar").textContent = c.type === "password" ? "Mostrar" : "Esconder"; };
    $("#c-copiar").onclick = () => { copiar($("#c-chave").value); avisar("Chave copiada."); };
    window.addEventListener("resize", () => $("#abrir-lateral").classList.toggle("oculto", window.innerWidth > 820 && !document.body.classList.contains("lateral-fechada")));
  }

  iniciar();
})();
