"use strict";
// Editor visual das notas. Mostra formatado, salva em Markdown (que é o que o Codex lê).
// Suporta: negrito, itálico, riscado, título (##), subtítulo (###), listas, lista numerada, separador.

const Editor = (() => {
  const escH = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  // ---------- Markdown -> HTML ----------
  function inline(s) {
    return escH(s)
      .replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
      .replace(/~~(.+?)~~/g, "<s>$1</s>")
      .replace(/(^|[^*])\*(?!\s)(.+?)\*(?!\*)/g, "$1<i>$2</i>");
  }
  function paraHtml(md) {
    const linhas = md.replace(/\r/g, "").split("\n");
    let html = "";
    const pilha = []; // listas abertas: {tipo, nivel}
    const fechaAte = (nivel) => { while (pilha.length && pilha[pilha.length - 1].nivel >= nivel) html += `</li></${pilha.pop().tipo}>`; };
    // separador, título e tabela: as linhas em branco em volta são só formatação do Markdown
    const ehBloco = (l) => /^\s*(-{3,}|\*{3,})\s*$/.test(l || "") || /^#{1,3}\s/.test(l || "") || /^\s*\|.*\|\s*$/.test(l || "");
    for (let idx = 0; idx < linhas.length; idx++) {
      const l = linhas[idx];
      // linha em branco colada num separador é só formatação do Markdown, não aparece no editor
      if (!l.trim() && (ehBloco(linhas[idx - 1]) || ehBloco(linhas[idx + 1]))) continue;
      if (/^\s*\|.*\|\s*$/.test(l)) { // tabela Markdown: junta as linhas seguidas
        fechaAte(0);
        const linhasT = [];
        while (idx < linhas.length && /^\s*\|.*\|\s*$/.test(linhas[idx])) linhasT.push(linhas[idx++]);
        idx--;
        const celulas = (t) => t.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map((c) => inline(c.trim().replace(/\\\|/g, "|")) || "<br>");
        const dados = linhasT.filter((t) => !/^\s*\|[\s:\-|]+\|\s*$/.test(t)).map(celulas);
        html += "<table>" + dados.map((r, i) => "<tr>" + r.map((c) => i ? `<td>${c}</td>` : `<th>${c}</th>`).join("") + "</tr>").join("") + "</table>";
        continue;
      }
      const m = l.match(/^(\s*)([-*]|\d+[.)])\s+(.*)$/);
      if (m) {
        const nivel = Math.floor(m[1].replace(/\t/g, "  ").length / 2);
        const tipo = /\d/.test(m[2]) ? "ol" : "ul";
        const topo = pilha[pilha.length - 1];
        if (topo && topo.nivel > nivel) fechaAte(nivel + 1);
        const t2 = pilha[pilha.length - 1];
        if (!t2 || t2.nivel < nivel) { html += `<${tipo}><li>`; pilha.push({ tipo, nivel }); }
        else if (t2.tipo !== tipo) { fechaAte(nivel); html += `<${tipo}><li>`; pilha.push({ tipo, nivel }); }
        else html += `</li><li>`;
        html += inline(m[3]) || "<br>";
        continue;
      }
      fechaAte(0);
      if (/^\s*(-{3,}|\*{3,})\s*$/.test(l)) html += "<hr>";
      else if (/^###\s+/.test(l)) html += `<h3>${inline(l.replace(/^###\s+/, ""))}</h3>`;
      else if (/^#{1,2}\s+/.test(l)) html += `<h2>${inline(l.replace(/^#{1,2}\s+/, ""))}</h2>`;
      else html += `<div>${inline(l) || "<br>"}</div>`;
    }
    fechaAte(0);
    return html || "<div><br></div>";
  }

  // ---------- HTML -> Markdown ----------
  function inlineMd(no) {
    let s = "";
    for (const n of no.childNodes) {
      if (n.nodeType === 3) { s += n.textContent.replace(/ /g, " "); continue; }
      if (n.nodeType !== 1) continue;
      const tag = n.tagName, dentro = inlineMd(n);
      const peso = n.style && (n.style.fontWeight === "bold" || Number(n.style.fontWeight) >= 600);
      if (tag === "BR") s += "";
      else if (tag === "UL" || tag === "OL") continue; // sublistas tratadas no item
      else if (!dentro.trim()) s += dentro;
      else if (tag === "B" || tag === "STRONG" || peso) s += `**${dentro.trim()}**` + (dentro.endsWith(" ") ? " " : "");
      else if (tag === "I" || tag === "EM") s += `*${dentro.trim()}*` + (dentro.endsWith(" ") ? " " : "");
      else if (tag === "S" || tag === "STRIKE" || tag === "DEL") s += `~~${dentro.trim()}~~` + (dentro.endsWith(" ") ? " " : "");
      else s += dentro;
    }
    return s;
  }
  function lista(el, nivel, saida) {
    let i = 1;
    for (const li of el.children) {
      if (li.tagName !== "LI") continue;
      const marca = el.tagName === "OL" ? `${i++}.` : "-";
      saida.push(`${"  ".repeat(nivel)}${marca} ${inlineMd(li).trim()}`);
      for (const sub of li.children) if (sub.tagName === "UL" || sub.tagName === "OL") lista(sub, nivel + 1, saida);
    }
  }
  function paraMd(raiz) {
    const saida = [];
    for (const n of raiz.childNodes) {
      if (n.nodeType === 3) { if (n.textContent.trim()) saida.push(n.textContent); continue; }
      if (n.nodeType !== 1) continue;
      const tag = n.tagName;
      if (tag === "H1" || tag === "H2") saida.push(`## ${inlineMd(n).trim()}`);
      else if (tag === "H3" || tag === "H4") saida.push(`### ${inlineMd(n).trim()}`);
      else if (tag === "UL" || tag === "OL") lista(n, 0, saida);
      else if (tag === "HR") saida.push("---");
      else if (tag === "TABLE") {
        const rows = [...n.querySelectorAll("tr")].map((tr) => [...tr.children].map((c) => inlineMd(c).trim().replace(/\|/g, "\\|")));
        rows.forEach((r, i) => {
          saida.push(`| ${r.join(" | ")} |`);
          if (i === 0) saida.push(`|${r.map(() => "---").join("|")}|`);
        });
      }
      else if (tag === "BR") saida.push("");
      else if (n.querySelector("ul,ol,h2,h3,hr,div,table")) saida.push(...paraMd(n).split("\n"));
      else saida.push(inlineMd(n));
    }
    while (saida.length && !saida[saida.length - 1].trim()) saida.pop();
    // Separador com linha em branco em volta: senão "texto\n---" vira título em Markdown padrão.
    const final = [];
    // linha em branco em volta de separador, título e tabela (senão "texto\n---" vira título em Markdown)
    const bloco = (l) => l === "---" || /^#{2,3} /.test(l) || /^\| /.test(l) || /^\|---/.test(l);
    const tabela = (l) => /^\|/.test(l || "");
    saida.forEach((l, i) => {
      const ant = final[final.length - 1];
      if (bloco(l) && final.length && ant !== "" && !(tabela(l) && tabela(ant))) final.push("");
      final.push(l);
      const prox = saida[i + 1];
      if (bloco(l) && prox !== undefined && prox !== "" && !(tabela(l) && tabela(prox)) && !bloco(prox)) final.push("");
    });
    return final.join("\n");
  }

  // ---------- comportamento ----------
  function iniciar(el, aoMudar) {
    document.execCommand("defaultParagraphSeparator", false, "div");
    const mudou = () => aoMudar(paraMd(el));
    el.addEventListener("input", mudou);

    // colar sempre como texto puro (nada de lixo de formatação do Word/site)
    el.addEventListener("paste", (e) => {
      e.preventDefault();
      document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
    });

    const blocoAtual = () => {
      let n = getSelection().anchorNode;
      while (n && n.parentNode !== el && n !== el) n = n.parentNode;
      return n && n !== el ? n : null;
    };
    const cmd = {
      negrito: () => document.execCommand("bold"),
      italico: () => document.execCommand("italic"),
      riscado: () => document.execCommand("strikeThrough"),
      titulo: () => document.execCommand("formatBlock", false, blocoAtual()?.tagName === "H2" ? "div" : "h2"),
      subtitulo: () => document.execCommand("formatBlock", false, blocoAtual()?.tagName === "H3" ? "div" : "h3"),
      lista: () => document.execCommand("insertUnorderedList"),
      numerada: () => document.execCommand("insertOrderedList"),
      separador: () => document.execCommand("insertHTML", false, "<hr><div><br></div>"),
    };
    const executar = (nome) => { el.focus(); cmd[nome](); mudou(); };

    el.addEventListener("keydown", (e) => {
      const mod = e.ctrlKey || e.metaKey;
      if (mod && !e.shiftKey && e.key.toLowerCase() === "b") { e.preventDefault(); executar("negrito"); }
      else if (mod && !e.shiftKey && e.key.toLowerCase() === "i") { e.preventDefault(); executar("italico"); }
      else if (mod && e.shiftKey && e.key.toLowerCase() === "x") { e.preventDefault(); executar("riscado"); }
      else if (mod && e.key === "1") { e.preventDefault(); executar("titulo"); }
      else if (mod && e.key === "2") { e.preventDefault(); executar("subtitulo"); }
      else if (e.key === "Tab" && getSelection().anchorNode?.parentElement?.closest("li")) {
        e.preventDefault(); document.execCommand(e.shiftKey ? "outdent" : "indent"); mudou();
      }
    });

    // Atalhos estilo Markdown no começo da linha: "- ", "1. ", "## ", "### ", "---"+Enter
    el.addEventListener("input", (e) => {
      const no = getSelection().anchorNode;
      if (!no) return;
      // e.data pode ser só " " (teclado) ou um pedaço maior (ditado, autocorretor): vale se tiver espaço
      if (e.inputType === "insertText" && e.data?.includes(" ") && no.nodeType === 3) {
        const bloco = no.parentElement;
        if (!bloco || bloco.closest("li,h2,h3") || !el.contains(bloco)) return;
        if (no.previousSibling || (bloco !== el && bloco.firstChild !== no)) return; // só no começo da linha
        const txt = no.textContent.replace(/ /g, " ");
        const m = txt.match(/^(###|##?|[-*]|1[.)]) /);
        if (!m) return;
        const resto = txt.length - m[0].length;
        const r = document.createRange(); r.setStart(no, 0); r.setEnd(no, m[0].length); r.deleteContents();
        const acao = m[1].startsWith("#") ? ["formatBlock", m[1] === "###" ? "h3" : "h2"]
          : m[1].startsWith("1") ? ["insertOrderedList"] : ["insertUnorderedList"];
        document.execCommand(acao[0], false, acao[1]);
        // cursor no fim do que já estava escrito na linha
        const alvo = getSelection().anchorNode;
        if (alvo && alvo.nodeType === 3 && resto <= alvo.length) getSelection().collapse(alvo, alvo.length);
        mudou();
      } else if (e.inputType === "insertParagraph") {
        // linha que ficou só com "---" (em qualquer nível) vira separador
        const atual = (no.nodeType === 3 ? no.parentElement : no).closest("div,p");
        let trocou = false;
        for (const b of el.querySelectorAll("div,p")) {
          if (b === atual || b.querySelector("*:not(br)") || !/^\s*-{3,}\s*$/.test(b.textContent)) continue;
          b.replaceWith(document.createElement("hr"));
          trocou = true;
        }
        if (trocou) mudou();
      }
    });

    return {
      definir: (md) => { el.innerHTML = paraHtml(md || ""); },
      executar,
      markdown: () => paraMd(el),
    };
  }

  return { iniciar, paraHtml, paraMd };
})();
