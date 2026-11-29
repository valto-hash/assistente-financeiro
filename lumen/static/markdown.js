// Markdown -> HTML, pequeno e seguro (escapa tudo antes de formatar). Sem bibliotecas externas: funciona offline.
(function () {
  const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const PALAVRAS = /\b(def|class|return|if|elif|else|for|while|in|import|from|as|with|try|except|finally|raise|async|await|function|const|let|var|new|this|true|false|True|False|None|null|undefined|public|private|static|void|int|float|string|bool|struct|fn|pub|use|match|SELECT|FROM|WHERE|JOIN|INSERT|UPDATE|DELETE|CREATE|TABLE|AND|OR|NOT|lambda|yield|export|default|interface|type|extends|implements|package|go|func|echo)\b/g;

  function colorir(codigo) {
    // codigo já escapado. Colore comentários, textos, números e palavras-chave sem mexer dentro dos já coloridos.
    const partes = [];
    const re = /(\/\/[^\n]*|#[^\n]*|--[^\n]*|\/\*[\s\S]*?\*\/)|(&quot;(?:[^&]|&(?!quot;))*?&quot;|'(?:[^'\\\n]|\\.)*'|`[^`]*`)|(\b\d+(?:\.\d+)?\b)/g;
    let ultimo = 0, m;
    while ((m = re.exec(codigo))) {
      partes.push(codigo.slice(ultimo, m.index).replace(PALAVRAS, '<span class="tk-k">$1</span>'));
      const cls = m[1] ? "tk-c" : m[2] ? "tk-s" : "tk-n";
      partes.push(`<span class="${cls}">${m[0]}</span>`);
      ultimo = re.lastIndex;
    }
    partes.push(codigo.slice(ultimo).replace(PALAVRAS, '<span class="tk-k">$1</span>'));
    return partes.join("");
  }

  // Fórmulas em LaTeX viram texto legível (modelos às vezes insistem em LaTeX).
  const SIMBOLOS = { times: "×", cdot: "·", approx: "≈", leq: "≤", le: "≤", geq: "≥", ge: "≥", neq: "≠", ne: "≠", pm: "±",
    div: "÷", infty: "∞", sum: "Σ", prod: "Π", alpha: "α", beta: "β", gamma: "γ", delta: "δ", Delta: "Δ", theta: "θ",
    lambda: "λ", mu: "μ", pi: "π", sigma: "σ", rightarrow: "→", to: "→", Rightarrow: "⇒", ldots: "…", dots: "…", quad: "  " };
  function formula(f) {
    let t = f.trim();
    for (let k = 0; k < 5; k++) t = t.replace(/\^\{([^{}]*)\}/g, "^($1)").replace(/\\[dt]?frac\{([^{}]*)\}\{([^{}]*)\}/g, "($1)/($2)").replace(/\\sqrt\{([^{}]*)\}/g, "√($1)");
    t = t.replace(/\\(text|mathrm|mathbf|textbf|operatorname)\{([^{}]*)\}/g, "$2").replace(/\\(left|right|big|Big)/g, "")
      .replace(/\^\{([^{}]*)\}/g, "^($1)").replace(/_\{([^{}]*)\}/g, "_$1").replace(/\\[,;! ]/g, " ").replace(/\\%/g, "%")
      .replace(/\\([A-Za-z]+)/g, (m, n) => SIMBOLOS[n] ?? n).replace(/[{}]/g, "").replace(/\s+/g, " ");
    return t.trim();
  }

  function inline(t) {
    const codigos = [];
    t = t.replace(/\\\((.+?)\\\)/g, (_, f) => { codigos.push(formula(f)); return `\u0000${codigos.length - 1}\u0000`; });
    t = t.replace(/`([^`\n]+)`/g, (_, c) => { codigos.push(c); return `\u0000${codigos.length - 1}\u0000`; });
    t = t.replace(/!\[([^\]]*)\]\((https?:[^)\s]+)\)/g, '<img alt="$1" src="$2">');
    t = t.replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
    t = t.replace(/(^|[\s(])(https?:\/\/[^\s<)]+[^\s<).,;:!?])/g, '$1<a href="$2" target="_blank" rel="noopener noreferrer">$2</a>');
    t = t.replace(/\*\*([^*\n]+)\*\*/g, "<strong>$1</strong>").replace(/__([^_\n]+)__/g, "<strong>$1</strong>");
    t = t.replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, "$1<em>$2</em>").replace(/(^|[^\w])_([^_\n]+)_(?!\w)/g, "$1<em>$2</em>");
    t = t.replace(/~~([^~\n]+)~~/g, "<del>$1</del>");
    return t.replace(/\u0000(\d+)\u0000/g, (_, i) => `<code>${codigos[+i]}</code>`);
  }

  function tabela(linhas) {
    const cel = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
    const cab = cel(linhas[0]);
    const alin = cel(linhas[1]).map((c) => (c.endsWith(":") ? (c.startsWith(":") ? "center" : "right") : "left"));
    let h = '<div class="tabela"><table><thead><tr>' + cab.map((c, i) => `<th style="text-align:${alin[i] || "left"}">${inline(c)}</th>`).join("") + "</tr></thead><tbody>";
    for (const l of linhas.slice(2)) h += "<tr>" + cel(l).map((c, i) => `<td style="text-align:${alin[i] || "left"}">${inline(c)}</td>`).join("") + "</tr>";
    return h + "</tbody></table></div>";
  }

  function render(fonte) {
    const blocos = [];
    let t = esc(fonte || "").replace(/\r\n/g, "\n");
    // blocos de código (inclusive um ainda aberto enquanto a resposta chega)
    t = t.replace(/```([\w+#.-]*)[^\n]*\n([\s\S]*?)(?:```|$(?![\s\S]))/g, (_, ling, cod) => {
      blocos.push({ ling, cod: cod.replace(/\n$/, "") });
      return `\n\u0001${blocos.length - 1}\u0001\n`;
    });
    const formulas = [];
    t = t.replace(/\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$/g, (_, a, b) => { formulas.push(formula(a || b)); return `\n\u0002${formulas.length - 1}\u0002\n`; });
    const linhas = t.split("\n");
    const out = [];
    let i = 0;
    while (i < linhas.length) {
      const l = linhas[i];
      let m;
      if ((m = l.match(/^\u0001(\d+)\u0001$/))) {
        const b = blocos[+m[1]];
        out.push(`<div class="codigo"><div class="codigo-topo"><span>${b.ling || "código"}</span><button class="copiar-codigo" type="button">Copiar</button></div><pre><code>${colorir(b.cod)}</code></pre></div>`);
        i++; continue;
      }
      if ((m = l.match(/^\s*\u0002(\d+)\u0002\s*$/))) { out.push(`<div class="formula">${formulas[+m[1]]}</div>`); i++; continue; }
      if (!l.trim()) { i++; continue; }
      if ((m = l.match(/^(#{1,6})\s+(.*)$/))) { const n = Math.min(m[1].length + 1, 6); out.push(`<h${n}>${inline(m[2])}</h${n}>`); i++; continue; }
      if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { out.push("<hr>"); i++; continue; }
      if (/^\s*\|.*\|\s*$/.test(l) && i + 1 < linhas.length && /^\s*\|?\s*:?-{2,}[-:|\s]*$/.test(linhas[i + 1])) {
        const tl = [linhas[i], linhas[i + 1]];
        i += 2;
        while (i < linhas.length && /^\s*\|.*\|\s*$/.test(linhas[i])) tl.push(linhas[i++]);
        out.push(tabela(tl)); continue;
      }
      if (/^&gt;\s?/.test(l)) {
        const q = [];
        while (i < linhas.length && /^&gt;\s?/.test(linhas[i])) q.push(linhas[i++].replace(/^&gt;\s?/, ""));
        out.push(`<blockquote>${render_inline_par(q)}</blockquote>`); continue;
      }
      if (/^\s*([-*+]|\d+[.)])\s+/.test(l)) { const r = lista(linhas, i); out.push(r.html); i = r.i; continue; }
      const p = [];
      while (i < linhas.length && linhas[i].trim() && !/^(#{1,6}\s|\u0001|\s*\u0002|&gt;|\s*([-*+]|\d+[.)])\s+|\s*\|.*\|\s*$)/.test(linhas[i])) p.push(linhas[i++]);
      if (!p.length) p.push(linhas[i++]);
      out.push(`<p>${p.map(inline).join("<br>")}</p>`);
    }
    return out.join("\n");
  }

  function render_inline_par(linhas) { return linhas.map(inline).join("<br>"); }

  function lista(linhas, i) {
    const base = linhas[i].match(/^(\s*)/)[1].length;
    const ordenada = /^\s*\d+[.)]\s+/.test(linhas[i]);
    const ini = ordenada ? parseInt(linhas[i].trim(), 10) : 1;
    let h = ordenada ? `<ol${ini !== 1 ? ` start="${ini}"` : ""}>` : "<ul>";
    while (i < linhas.length) {
      const l = linhas[i];
      if (!l.trim()) { if (i + 1 < linhas.length && /^\s*([-*+]|\d+[.)])\s+/.test(linhas[i + 1])) { i++; continue; } break; }
      const recuo = l.match(/^(\s*)/)[1].length;
      const m = l.match(/^\s*([-*+]|\d+[.)])\s+(.*)$/);
      if (m && recuo === base && /^\d/.test(m[1]) !== ordenada) break;
      if (m && recuo === base) {
        let item = m[2].replace(/^\[ \]\s/, "☐ ").replace(/^\[x\]\s/i, "☑ ");
        i++;
        let sub = "";
        while (i < linhas.length && linhas[i].trim() && linhas[i].match(/^(\s*)/)[1].length > base) {
          if (/^\s*([-*+]|\d+[.)])\s+/.test(linhas[i])) { const r = lista(linhas, i); sub += r.html; i = r.i; }
          else item += " " + linhas[i++].trim();
        }
        h += `<li>${inline(item)}${sub}</li>`;
      } else if (recuo > base) {
        const r = lista(linhas, i); h += r.html; i = r.i;
      } else break;
    }
    return { html: h + (ordenada ? "</ol>" : "</ul>"), i };
  }

  window.Markdown = { render, esc };
})();
