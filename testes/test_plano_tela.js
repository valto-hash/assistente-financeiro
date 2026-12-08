// Testa o plano de compra e o rebalanceamento calculados na tela (função plano() do index.html) com milhares de
// carteiras aleatórias. É dinheiro de verdade: nenhuma linha pode estar errada.
// Uso (na raiz do repositório): node testes/test_plano_tela.js [quantidade, padrão 3000]
// Sobe o servidor de teste sozinho (python3 testes/servidor_teste.py) e precisa do Playwright instalado.
const { chromium } = require('playwright');
const { spawn } = require('child_process');
const path = require('path'), os = require('os'), fs = require('fs');
const N = +process.argv[2] || 3000, PORTA = 8765, URL = `http://127.0.0.1:${PORTA}`;

(async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'plano-'));
  const srv = spawn('python3', ['testes/servidor_teste.py'], {cwd: path.join(__dirname, '..'), env: {...process.env, DATA_DIR: dir}, stdio: 'ignore'});
  let pronto = false;
  for (let i = 0; i < 60 && !pronto; i++) { try { pronto = (await fetch(URL + '/api/saude')).ok; } catch {} if (!pronto) await new Promise(r => setTimeout(r, 500)); }
  if (!pronto) { console.log('FALHA servidor de teste não subiu'); srv.kill(); process.exit(1); }
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const errosPagina = [];
  page.on('pageerror', e => errosPagina.push(e.message));
  await page.goto(URL);
  await page.waitForFunction(() => typeof plano === 'function' && typeof RF === 'object');
  const res = await page.evaluate(N => {
    let semente = 20261129;
    const rnd = () => (semente = (semente * 1103515245 + 12345) % 2147483648) / 2147483648;
    const escolhe = xs => xs[Math.floor(rnd() * xs.length)];
    const RFs = Object.keys(RF), B3 = ['PETR4', 'VALE3', 'ITUB4', 'BOVA11', 'IVVB11', 'HGLG11', 'KNCR11', 'GOLD11', 'WEGE3', 'TAEE11', 'SMAL11'];
    const erros = [], add = (k, msg) => { if (erros.length < 40) erros.push(`#${k}: ${msg}`); };
    const ant = {port: st.port, contas: st.contas, fin: st.fin, modo, aporte};
    for (let k = 0; k < N; k++) {
      // carteira recomendada aleatória (pesos somam 100)
      const tick = [...new Set(Array.from({length: 2 + Math.floor(rnd() * 7)}, () => rnd() < 0.35 ? escolhe(RFs) : escolhe([...B3, 'VOO', 'DOLAR'])))];
      let pesos = tick.map(() => rnd() + 0.05); const sp = pesos.reduce((a, b) => a + b, 0); pesos = pesos.map(p => Math.round(p / sp * 10000) / 100);
      pesos[0] = Math.round((pesos[0] + 100 - pesos.reduce((a, b) => a + b, 0)) * 100) / 100;
      const preco = t => RF[t] ? null : rnd() < 0.06 ? null : t === 'DOLAR' ? 5 + rnd() : t === 'VOO' ? 2500 + rnd() * 500 : Math.round((3 + rnd() * 600) * 100) / 100;
      const sug = tick.map((t, i) => ({ticker: t, nome: t, classe: RF[t] ? 'renda_fixa' : 'acao', peso: pesos[i], preco_brl: preco(t)}));
      // o que a pessoa já tem
      const atuais = [...new Set([...tick.filter(() => rnd() < 0.5), ...(rnd() < 0.3 ? [escolhe(B3)] : [])])];
      const ativos = atuais.map(t => ({ticker: t, valor: Math.round(rnd() * 50000 * 100) / 100}));
      const total = ativos.reduce((a, x) => a + x.valor, 0);
      const liq = sug.find(s => ['TESOURO_SELIC', 'CDB_CDI', 'PORQUINHO'].includes(s.ticker));
      const falta = rnd() < 0.3 && liq ? Math.round(rnd() * 8000) : 0;
      // decisões do servidor para o que já tem (coerentes: venda nunca maior que a posição, cotas inteiras)
      const acoes = ativos.map(a => {
        const s = sug.find(x => x.ticker === a.ticker), alvo = (s ? s.peso : 0) / 100 * total, dif = alvo - a.valor, pc = preco(a.ticker) || null;
        if (Math.abs(dif) < 1) return {ativo: a.ticker, acao: 'MANTER', valor: 0};
        if (RF[a.ticker] || !pc) return {ativo: a.ticker, acao: dif < 0 ? 'REDUZIR' : 'AUMENTAR', valor: Math.max(dif, -a.valor)};
        let c = Math.floor(Math.abs(dif) / pc + 1e-9); if (dif < 0) c = Math.min(c, Math.floor(a.valor / pc));
        return {ativo: a.ticker, acao: !s ? 'VENDER' : dif < 0 ? 'REDUZIR' : 'AUMENTAR', valor: Math.sign(dif) * c * pc, cotas: c, preco_cota: pc};
      });
      st.port = {sugerida: sug, ativos, total, acoes, orcamento: {reserva_ativo: falta ? liq.ticker : null, reserva_falta: falta}};
      st.contas = null; st.fin = null;
      // 1) dinheiro novo
      modo = 'aporte'; aporte = escolhe([0, 1, 50, 100, 999.99, 1000, 5000, 12345.67, 100000, 2500000]);
      const ls = plano(), inv = investivel();
      const soma = ls.reduce((a, x) => a + x.valor, 0) + (st.sobra || 0);
      if (Math.abs(soma - inv) > 0.02) add(k, `aporte ${inv}: plano soma ${soma.toFixed(2)}`);
      for (const x of ls) {
        if (x.valor < -1e-9) add(k, `${x.ticker}: valor negativo ${x.valor}`);
        if (!RF[x.ticker] && !FRACIONAVEL.has(x.ticker)) {
          if (!x.preco_brl && x.valor > 0) add(k, `${x.ticker}: compra sem cotação`);
          if (x.preco_brl && (x.cotas !== Math.floor(x.cotas) || Math.abs(x.valor - x.cotas * x.preco_brl) > 0.01)) add(k, `${x.ticker}: ${x.cotas} cotas x ${x.preco_brl} ≠ ${x.valor}`);
        }
      }
      if (falta && inv > 0) { const r = ls.find(x => x.reserva); if (!r || Math.abs(r.reserva - Math.min(inv, falta)) > 0.01) add(k, `reserva: esperado ${Math.min(inv, falta)}, veio ${r && r.reserva}`); }
      // 2) rebalancear o que tem
      if (total > 0) {
        modo = 'rebal';
        const lr = plano(), tem = Object.fromEntries(ativos.map(a => [a.ticker, a.valor]));
        for (const x of lr) {
          if (x.valor < 0 && -x.valor > (tem[x.ticker] || 0) + 0.01) add(k, `rebal ${x.ticker}: vende ${-x.valor} mas tem ${tem[x.ticker] || 0}`);
          if (x.valor > 0 && !(x.ticker in tem) && !RF[x.ticker] && !FRACIONAVEL.has(x.ticker) && (x.cotas !== Math.floor(x.cotas) || Math.abs(x.valor - x.cotas * x.preco_brl) > 0.01))
            add(k, `rebal ${x.ticker}: compra fora de cotas inteiras`);
        }
        const liquido = lr.reduce((a, x) => a + x.valor, 0) + (st.sobra || 0);
        if (Math.abs(liquido) > 0.02) add(k, `rebal: compras - vendas - sobra = ${liquido.toFixed(2)} (devia ser 0)`);
      }
      // 3) parte da carteira fora das contas (ordens_suspensas do servidor): a tela não monta plano nenhum e diz o motivo
      if (k % 10 === 0) {
        st.port = {...st.port, ordens_suspensas: 'A carteira não entrou inteira nas contas.'};
        for (const m of ['aporte', 'rebal']) {
          modo = m; const l = plano();
          if (l.length || (st.sobra || 0) !== 0) add(k, `ordens suspensas, mas o plano (${m}) tem ${l.length} linhas`);
        }
        if (!planoHtml().includes('Sem plano de compra')) add(k, 'ordens suspensas sem o aviso na tela');
      }
    }
    Object.assign(st, {port: ant.port, contas: ant.contas, fin: ant.fin}); modo = ant.modo; aporte = ant.aporte;
    return erros;
  }, N);
  await browser.close(); srv.kill();
  const falhas = [...res, ...errosPagina.map(e => 'erro na página: ' + e)];
  for (const f of falhas.slice(0, 25)) console.log('  FALHA ' + f);
  console.log(falhas.length ? `\n${falhas.length} FALHA(S)` : `  ok   ${N} planos de compra e rebalanceamentos aleatórios sem nenhum erro\n\nTUDO OK`);
  process.exit(falhas.length ? 1 : 0);
})().catch(e => { console.log('FALHA ' + e.message); process.exit(1); });
