"use strict";
const $ = (s) => document.querySelector(s);

// erros da interface vão para o log do app (só a mensagem técnica, nunca o texto das notas)
const logErro = (msg) => fetch("/api/log", { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ msg: String(msg).slice(0, 800) }) }).catch(() => {});
window.addEventListener("error", (e) => logErro(`${e.message} @ ${(e.filename || "").split("/").pop()}:${e.lineno}`));
window.addEventListener("unhandledrejection", (e) => logErro(`promessa: ${e.reason?.message || e.reason}`));
const api = async (url, opts = {}) => {
  const r = await fetch(url, { headers: { "Content-Type": "application/json" }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
};

let rid = null, dados = null, vista = "rapida", salvarTimer = null, ultimoTrab = null;

// ---------- abas ----------
function aba(nome) {
  document.querySelectorAll(".aba").forEach((b) => b.classList.toggle("ativa", b.dataset.aba === nome));
  document.querySelectorAll(".painel").forEach((p) => p.classList.toggle("ativo", p.id === nome));
  if (nome === "notas") $("#ed-notas").focus();
  if (nome === "rascunho") $("#txt-rascunho").focus();
}
document.querySelectorAll(".aba").forEach((b) => (b.onclick = () => aba(b.dataset.aba)));
document.addEventListener("keydown", (e) => {
  if (e.ctrlKey && e.code === "Space") {
    e.preventDefault();
    aba($("#notas").classList.contains("ativo") ? "rascunho" : "notas");
  }
  if (e.key === "Escape") document.querySelectorAll(".sobre").forEach((s) => (s.hidden = true));
});

// ---------- abrir / criar ----------
async function abrir(id) {
  await salvarNotasAgora();
  dados = await api(`/api/reunioes/${id}`);
  rid = id;
  localStorage.setItem("rid", id);
  $("#titulo").value = dados.meta.titulo === "Sem título" ? "" : dados.meta.titulo;
  $("#assunto").value = dados.meta.assunto || "";
  editor.definir(dados.notas);
  marcarVazio($("#ed-notas"));
  desenharRascunho(dados.rascunho);
  desenharResultado();
  $("#hist").hidden = true;
}
async function nova() {
  const { id } = await api("/api/reunioes", { method: "POST", body: {} });
  await abrir(id);
  aba("notas");
}
$("#btn-nova").onclick = nova;

// ---------- notas (salva sozinho) ----------
let pendente = null; // {alvo, md} ainda não salvo
async function salvarNotasAgora() {
  clearTimeout(salvarTimer);
  if (!pendente) return;
  const { alvo, md } = pendente;
  pendente = null;
  await api(`/api/reunioes/${alvo}/notas`, { method: "PUT", body: { texto: md } });
}
// dica cinza ("Anote aqui...") quando o editor está vazio
const marcarVazio = (el) => el.classList.toggle("vazia", !el.textContent.trim() && !el.querySelector("hr,table,li"));
const editor = Editor.iniciar($("#ed-notas"), (md) => {
  marcarVazio($("#ed-notas"));
  pendente = { alvo: rid, md };
  clearTimeout(salvarTimer);
  salvarTimer = setTimeout(salvarNotasAgora, 500);
});
window.addEventListener("beforeunload", () => {
  if (pendente) navigator.sendBeacon?.(`/api/reunioes/${pendente.alvo}/notas-beacon`, new Blob([pendente.md], { type: "text/plain" }));
});

// editor do Resultado: salva na ata que está aberta (rápida ou completa)
let ataTimer = null, ataPendente = null;
async function salvarAtaAgora() {
  clearTimeout(ataTimer);
  if (!ataPendente) return;
  const { alvo, v, md } = ataPendente;
  ataPendente = null;
  await api(`/api/reunioes/${alvo}/ata`, { method: "PUT", body: { vista: v, texto: md } });
}
const editorRes = Editor.iniciar($("#conteudo-res"), (md) => {
  if (vista === "transc") return;
  const v = vista, alvo = rid;
  dados[v === "rapida" ? "ata_rapida" : "ata"] = md;
  dados.meta[v === "rapida" ? "rapida_editada" : "ata_editada"] = true;
  renderizado = `${alvo}|${v}|${md}`;
  $("#res-editada").hidden = false;
  if (dados.publicacao?.revisao) { dados.publicacao.mudou_depois = true; desenharPublicacao(); }
  clearTimeout(ataTimer);
  ataPendente = { alvo, v, md };
  ataTimer = setTimeout(salvarAtaAgora, 600);
});

document.querySelectorAll(".ferramentas button").forEach((b) => {
  b.onmousedown = (e) => e.preventDefault(); // não tira o cursor do texto
  b.onclick = () => (b.closest(".ferramentas").dataset.ed === "res" ? editorRes : editor).executar(b.dataset.cmd);
});
function salvarMeta() {
  api(`/api/reunioes/${rid}/meta`, { method: "PUT", body: { titulo: $("#titulo").value.trim(), assunto: $("#assunto").value.trim() } });
}
$("#titulo").addEventListener("change", salvarMeta);
$("#assunto").addEventListener("change", salvarMeta);

// ---------- rascunho ----------
const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function desenharRascunho(itens, pendente) {
  const l = $("#lista-rascunho");
  if (!itens.length && !pendente) {
    l.innerHTML = `<p class="vazio-rasc">Aqui você tira dúvidas rápidas sem sair da tela.<br>Digite uma sigla ou termo embaixo (ex.: <i>LOI</i>, <i>SLA</i>) e tecle Enter. A resposta aparece aqui, pequena e em cinza.<br><br>Ctrl+Espaço volta para as Notas.</p>`;
    return;
  }
  l.innerHTML = itens.map((i) => `<div class="p">${esc(i.p)}</div><div class="r">${esc(i.r)}</div>`).join("") +
    (pendente ? `<div class="p">${esc(pendente)}</div><div class="r">…</div>` : "");
  l.scrollTop = l.scrollHeight;
}
$("#form-rascunho").onsubmit = async (e) => {
  e.preventDefault();
  const q = $("#txt-rascunho").value.trim();
  if (!q) return;
  $("#txt-rascunho").value = "";
  desenharRascunho(dados.rascunho, q);
  try {
    const r = await api(`/api/reunioes/${rid}/rascunho`, { method: "POST", body: { pergunta: q } });
    dados.rascunho = r.itens;
    desenharRascunho(dados.rascunho);
  } catch (err) {
    desenharRascunho(dados.rascunho);
    $("#lista-rascunho").insertAdjacentHTML("beforeend", `<div class="p">${esc(q)}</div><div class="r erro">sem resposta (${esc(err.message)})</div>`);
  }
};

// ---------- resultado ----------
function md(txt) {
  const linhas = txt.split("\n"); let html = "", lista = false, tabela = false;
  const inline = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
  const fecha = () => { if (lista) html += "</ul>"; if (tabela) html += "</table>"; lista = tabela = false; };
  for (const l of linhas) {
    if (/^\s*\|/.test(l)) {
      if (/^\s*\|[\s:\-|]+\|\s*$/.test(l)) continue;
      const cel = l.trim().replace(/^\||\|$/g, "").split("|").map((c) => inline(c.trim()));
      if (!tabela) { fecha(); html += "<table><tr>" + cel.map((c) => `<th>${c}</th>`).join("") + "</tr>"; tabela = true; }
      else html += "<tr>" + cel.map((c) => `<td>${c}</td>`).join("") + "</tr>";
      continue;
    }
    if (/^#{1,6}\s/.test(l)) { fecha(); html += `<h3>${inline(l.replace(/^#+\s*/, ""))}</h3>`; continue; }
    if (/^\s*[-*]\s/.test(l)) { if (tabela) fecha(); if (!lista) { html += "<ul>"; lista = true; } html += `<li>${inline(l.replace(/^\s*[-*]\s/, ""))}</li>`; continue; }
    fecha();
    if (l.trim()) html += `<p>${inline(l)}</p>`;
  }
  fecha();
  return html;
}
function textoVista() {
  if (!dados) return "";
  return { rapida: dados.ata_rapida, completa: dados.ata, transc: dados.transcricao }[vista] || "";
}
function desenharResultado() {
  const tem = dados.ata_rapida || dados.ata || dados.transcricao;
  $("#aba-resultado").hidden = !tem;
  if (vista === "rapida" && !dados.ata_rapida && dados.ata) vista = "completa";
  if (vista !== "transc" && !dados.ata_rapida && !dados.ata && dados.transcricao) vista = "transc";
  $("#v-rapida").hidden = !dados.ata_rapida;
  ["rapida", "completa", "transc"].forEach((v) => $(`#v-${v === "transc" ? "transc" : v}`).classList.toggle("ativa", v === vista));
  $("#v-completa").hidden = !dados.ata;
  $("#v-transc").hidden = !dados.transcricao;
  $("#btn-quem").hidden = !dados.transcricao;
  const t = textoVista();
  const el = $("#conteudo-res");
  const editavel = vista !== "transc";
  $("#ferr-res").hidden = !editavel;
  $("#res-editada").hidden = !(editavel && dados.meta[vista === "rapida" ? "rapida_editada" : "ata_editada"]);
  desenharPublicacao();
  const chave = `${rid}|${vista}|${t}`;
  if (chave === renderizado) return; // nada mudou: não mexe (não perde o cursor de quem está editando)
  renderizado = chave;
  el.contentEditable = editavel ? "true" : "false";
  if (editavel) editorRes.definir(t);
  else el.innerHTML = t ? md(t) : `<p class="vazia">Ainda não gerada.</p>`;
}
let renderizado = "";
$("#v-rapida").onclick = () => { vista = "rapida"; desenharResultado(); };
$("#v-completa").onclick = () => { vista = "completa"; desenharResultado(); };
$("#v-transc").onclick = () => { vista = "transc"; desenharResultado(); };
// ---------- finalizar (enviar a ata revisada para a pasta do projeto) ----------
function desenharPublicacao() {
  const p = dados.publicacao || {};
  const pronto = p.habilitada && (dados.ata || dados.ata_rapida);
  $("#btn-finalizar").hidden = !pronto;
  $("#btn-finalizar").textContent = p.revisao && p.mudou_depois ? "Finalizar de novo" : "Finalizar";
  const e = $("#pub-estado");
  e.hidden = !(pronto && p.revisao);
  e.textContent = p.revisao ? `finalizada (versão ${p.revisao})${p.mudou_depois ? " · alterada depois" : ""}` : "";
}
$("#btn-finalizar").onclick = async () => {
  const p = dados.publicacao;
  if (p.revisao && !p.mudou_depois) { status(`a versão ${p.revisao} já está na pasta ${p.pasta}`); return; }
  const fica = ["áudio", "rascunho"];
  if (!p.inclui.includes("anotações")) fica.push("anotações");
  if (!p.inclui.includes("transcrição")) fica.push("transcrição");
  const msg = `Compartilhar a ata revisada com a pasta "${p.pasta}"?\n\n` +
    `Vai: ${p.inclui.join(", ")}.\nFica só no computador: ${fica.join(", ")}.` +
    (p.revisao ? `\n\nA versão ${p.revisao} continua lá; esta será a versão ${p.revisao + 1}.` : "");
  if (!confirm(msg)) return;
  await salvarAtaAgora(); // garante que a última edição entra
  $("#btn-finalizar").disabled = true;
  try {
    const r = await api(`/api/reunioes/${rid}/finalizar`, { method: "POST" });
    dados.publicacao = r.publicacao;
    desenharPublicacao();
    status(`finalizada: versão ${r.revisao} enviada para a pasta ${r.publicacao.pasta}`);
  } catch (err) { status(err.message, true); }
  finally { $("#btn-finalizar").disabled = false; }
};
$("#btn-copiar").onclick = async () => {
  await navigator.clipboard.writeText(textoVista());
  status("copiado");
};

// ---------- quem é quem ----------
async function desenharFalantes() {
  const box = $("#falantes");
  const lista = await api(`/api/reunioes/${rid}/falantes`);
  const curto = (r) => r.replace("Falante ", "F");
  box.innerHTML = `<p class="dica" style="margin:0 0 4px">Ouça cada voz (▶) e dê o nome. Se a mesma pessoa aparecer duas vezes, use "é a mesma que…" ou dê o mesmo nome.</p>` +
    lista.map((f) => `
    <div class="fal">
      <span><button data-ouvir="${esc(f.falante)}" title="ouvir">▶</button>${esc(curto(f.falante))} · ${f.pct}%</span>
      <span class="ex" title="${esc(f.exemplo)}">${esc(f.exemplo)}</span>
      <input data-f="${esc(f.falante)}" value="${esc(f.nome)}" placeholder="${esc(f.sugestao || "nome")}">
      <select data-juntar="${esc(f.falante)}" title="Juntar com outra voz que é a mesma pessoa">
        <option value="">é a mesma que…</option>
        ${lista.filter((o) => o.falante !== f.falante).map((o) => `<option value="${esc(o.falante)}">${esc(o.nome || curto(o.falante))}</option>`).join("")}
      </select>
    </div>`).join("") + `<div style="text-align:right;padding-top:4px"><button id="aplicar-nomes" class="mini">Aplicar</button></div>`;
  box.hidden = false;
  box.querySelectorAll("[data-ouvir]").forEach((b) => (b.onclick = () =>
    new Audio(`/api/reunioes/${rid}/trecho/${encodeURIComponent(b.dataset.ouvir)}`).play()));
  const lerNomes = () => {
    const nomes = {};
    box.querySelectorAll("input[data-f]").forEach((i) => (nomes[i.dataset.f] = i.value.trim() || ""));
    return nomes;
  };
  box.querySelectorAll("select[data-juntar]").forEach((s) => (s.onchange = async () => {
    if (!s.value) return;
    // guarda os nomes já digitados antes de juntar, para não perder
    await api(`/api/reunioes/${rid}/falantes`, { method: "PUT", body: lerNomes() });
    await api(`/api/reunioes/${rid}/juntar`, { method: "POST", body: { de: s.dataset.juntar, para: s.value } });
    await atualizarRes(false);
    await desenharFalantes();
    status("vozes juntadas");
  }));
  $("#aplicar-nomes").onclick = async () => {
    await api(`/api/reunioes/${rid}/falantes`, { method: "PUT", body: lerNomes() });
    box.hidden = true;
    await abrir(rid);
    aba("resultado");
  };
}
$("#btn-quem").onclick = async () => {
  const box = $("#falantes");
  if (!box.hidden) { box.hidden = true; return; }
  await desenharFalantes();
};

// ---------- gravar / organizar ----------
$("#btn-gravar").onclick = async () => {
  const st = await api("/api/status");
  try {
    if (st.gravando) await api("/api/parar", { method: "POST" });
    else await api(`/api/reunioes/${rid}/gravar`, { method: "POST" });
  } catch (e) { status(e.message, true); }
  tick();
};
// ---------- importar áudio (botão ou arrastar o arquivo para a janela) ----------
async function importar(arq) {
  if (!arq) return;
  if (dados.tem_audio && !confirm("Esta anotação já tem áudio. Substituir pelo arquivo importado?")) return;
  status(`importando ${arq.name}…`);
  const fd = new FormData();
  fd.append("arquivo", arq);
  try {
    const r = await fetch(`/api/reunioes/${rid}/audio`, { method: "POST", body: fd });
    const j = await r.json();
    if (!r.ok) throw new Error(j.detail || r.statusText);
    dados.tem_audio = true;
    status(`áudio importado (${mmss(j.segundos)}). Clique em Organizar.`);
  } catch (e) { status(e.message, true); }
}
$("#btn-importar").onclick = () => $("#arq-audio").click();
$("#arq-audio").onchange = (e) => { importar(e.target.files[0]); e.target.value = ""; };
document.addEventListener("dragover", (e) => e.preventDefault());
document.addEventListener("drop", (e) => {
  e.preventDefault();
  const arq = [...(e.dataTransfer?.files || [])].find((f) => /^(audio|video)\//.test(f.type) || /\.(mp3|m4a|ogg|opus|wav|aac|wma|flac)$/i.test(f.name));
  if (arq) importar(arq);
});

$("#btn-organizar").onclick = async () => {
  if ((dados.meta.ata_editada || dados.meta.rapida_editada) &&
      !confirm("Você editou o resultado. Organizar de novo vai gerar um resultado novo no lugar do seu. Continuar?")) return;
  pendente = null; clearTimeout(salvarTimer);
  await api(`/api/reunioes/${rid}/notas`, { method: "PUT", body: { texto: editor.markdown() } });
  await api(`/api/reunioes/${rid}/organizar`, { method: "POST" });
  ultimoTrab = "rodando";
  status("organizando…");
  tick();
};

function status(msg, erro) { const s = $("#status"); s.textContent = msg || ""; s.classList.toggle("erro", !!erro); }
const mmss = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;

async function tick() {
  let st;
  try { st = await api("/api/status"); } catch { return; }
  const meu = st.gravando && st.rid === rid;
  $("#btn-gravar").classList.toggle("on", st.gravando);
  $("#rec-txt").textContent = st.gravando ? (meu ? mmss(st.segundos) : "gravando outra") : "Gravar";
  if (st.erro) status("microfone: " + st.erro, true);
  const t = st.trabalhos[rid];
  if (t) { status(t.msg || "…"); ultimoTrab = "rodando"; if (t.etapa === "completa" || t.etapa === "audio") await atualizarRes(false); }
  else if (ultimoTrab === "rodando") {
    ultimoTrab = null;
    const d = await api(`/api/reunioes/${rid}`);
    const tr = d.trabalho || {};
    status(tr.erro ? "erro: " + tr.erro : (tr.msg || "pronto"), !!tr.erro);
    await atualizarRes(true);
  }
}
async function atualizarRes(mudarAba) {
  const d = await api(`/api/reunioes/${rid}`);
  const novaCompleta = d.ata && d.ata !== dados.ata;
  const novaRapida = d.ata_rapida && d.ata_rapida !== dados.ata_rapida;
  Object.assign(dados, { ata: d.ata, ata_rapida: d.ata_rapida, transcricao: d.transcricao, meta: d.meta, publicacao: d.publicacao });
  if (novaCompleta) vista = "completa"; else if (novaRapida) vista = "rapida";
  desenharResultado();
  if ((novaCompleta || novaRapida) && (mudarAba || novaRapida)) aba("resultado");
}
setInterval(tick, 1000);

// ---------- histórico ----------
const isoDia = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function intervalo() {
  const v = $("#periodo").value;
  $("#datas").hidden = v !== "datas";
  if (v === "datas") return { de: $("#de").value, ate: $("#ate").value };
  if (v === "") return { de: "", ate: "" };
  const d = new Date(); d.setDate(d.getDate() - Number(v));
  return { de: isoDia(d), ate: "" };
}
let buscaSeq = 0;
async function hist() {
  const seq = ++buscaSeq;
  const q = $("#busca").value.trim();
  const { de, ate } = intervalo();
  const itens = await api(`/api/busca?${new URLSearchParams({ q, de, ate })}`);
  if (seq !== buscaSeq) return; // chegou resposta de uma busca antiga
  const grupos = {};
  itens.forEach((i) => (grupos[i.assunto || "Sem assunto"] ||= []).push(i));
  const marcar = (t) => {
    let h = esc(t);
    for (const termo of q.split(/\s+/).filter(Boolean)) h = h.replace(new RegExp(termo.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "gi"), (m) => `<mark>${m}</mark>`);
    return h;
  };
  $("#lista-hist").innerHTML = itens.length ? Object.entries(grupos).map(([g, l]) =>
    `<div class="grupo">${esc(g)}</div>` + l.map((i) =>
      `<div class="item" data-id="${i.id}"><div class="item-l"><span>${marcar(i.titulo)}</span>` +
      (i.trecho ? `<span class="trecho"><i>${esc(i.onde)}:</i> ${marcar(i.trecho)}</span>` : "") +
      `</div><span class="item-dir"><span class="d">${dataCurta(i.criado)}${i.tem_ata ? " ✓" : ""}</span>` +
      `<button class="lixo" title="Apagar (vai para a Lixeira)">🗑</button></span></div>`).join("")).join("")
    : `<p class="dica">Nada encontrado.</p>`;
  $("#lista-hist").querySelectorAll(".item").forEach((el) => (el.onclick = () => abrir(el.dataset.id)));
  $("#lista-hist").querySelectorAll(".lixo").forEach((b) => (b.onclick = (e) => {
    e.stopPropagation();
    const el = b.closest(".item");
    apagar(el.dataset.id, el.querySelector(".item-l span").textContent);
  }));
}
const dataCurta = (c) => `${c.slice(8, 10)}/${c.slice(5, 7)}${c.slice(0, 4) !== String(new Date().getFullYear()) ? "/" + c.slice(2, 4) : ""}`;

// ---------- lixeira ----------
async function apagar(id, titulo) {
  if (!confirm(`Apagar "${titulo || "Sem título"}"?\n\nVai para a Lixeira (no fim da lista), de onde dá para recuperar.`)) return;
  try {
    if (id === rid) { await salvarNotasAgora(); await salvarAtaAgora(); }
    await api(`/api/reunioes/${id}`, { method: "DELETE" });
  } catch (e) { alert(e.message); return; }
  if (id === rid) { // apagou a que estava aberta: abre a mais recente, ou começa uma nova
    rid = null;
    const resto = await api("/api/reunioes");
    if (resto.length) await abrir(resto[0].id); else await nova();
    $("#hist").hidden = false;
  }
  await hist();
  carregarAssuntos();
}
async function lixeira() {
  const itens = await api("/api/lixeira");
  $("#btn-esvaziar").disabled = !itens.length;
  $("#lista-lixeira").innerHTML = itens.length ? itens.map((i) =>
    `<div class="item" data-id="${esc(i.id)}"><div class="item-l"><span>${esc(i.titulo || "Sem título")}</span>` +
    `<span class="trecho">${esc(i.assunto || "Sem assunto")} · apagada em ${dataCurta(i.apagada_em || "")}</span></div>` +
    `<span class="item-dir"><span class="d">${dataCurta(i.criado)}</span><button class="mini restaurar">Recuperar</button></span></div>`).join("")
    : `<p class="dica">A lixeira está vazia.</p>`;
  $("#lista-lixeira").querySelectorAll(".restaurar").forEach((b) => (b.onclick = async () => {
    try {
      const { id } = await api(`/api/lixeira/${encodeURIComponent(b.closest(".item").dataset.id)}/restaurar`, { method: "POST" });
      $("#lixeira").hidden = true;
      await abrir(id);
      carregarAssuntos();
    } catch (e) { alert(e.message); }
  }));
}
$("#btn-lixeira").onclick = async () => { await lixeira(); $("#lixeira").hidden = false; };
$("#btn-esvaziar").onclick = async () => {
  const n = $("#lista-lixeira").querySelectorAll(".item").length;
  if (!confirm(`Apagar de vez ${n === 1 ? "1 anotação" : n + " anotações"} da lixeira?\n\nIsso leva junto áudio, transcrição e ata, e NÃO dá para desfazer.`)) return;
  try { await api("/api/lixeira", { method: "DELETE" }); } catch (e) { alert(e.message); }
  await lixeira();
};
async function carregarAssuntos() {
  const as = await api("/api/assuntos");
  $("#lista-assuntos").innerHTML = as.map((a) => `<option value="${esc(a)}">`).join("");
}
let buscaTimer = null;
$("#btn-hist").onclick = async () => { await hist(); $("#hist").hidden = false; $("#busca").focus(); };
$("#busca").oninput = () => { clearTimeout(buscaTimer); buscaTimer = setTimeout(hist, 200); };
["#periodo", "#de", "#ate"].forEach((s) => ($(s).onchange = hist));
document.querySelectorAll(".fechar").forEach((b) => (b.onclick = () => (b.closest(".sobre").hidden = true)));

// ---------- ajustes ----------
$("#btn-ajustes").onclick = async () => {
  const r = await api("/api/perfil");
  $("#txt-perfil").value = r.texto;
  $("#info-ajustes").textContent = `Motor: ${r.config.motor} · Whisper: ${r.config.whisper_modelo} · Pasta: ${r.config.pasta_projeto}`;
  $("#ajustes").hidden = false;
};
$("#btn-ajuda").onclick = () => ($("#ajuda").hidden = false);

// ---------- relatar problema ----------
async function abrirRelatorio() {
  document.querySelectorAll(".sobre").forEach((s) => (s.hidden = true));
  $("#txt-relatorio").value = "gerando…";
  $("#relatorio").hidden = false;
  const r = await api("/api/relatorio");
  $("#txt-relatorio").value = r.texto;
}
async function copiarRelatorio() {
  const t = $("#txt-relatorio");
  try { await navigator.clipboard.writeText(t.value); }
  catch { t.select(); document.execCommand("copy"); }
}
$("#btn-relatar").onclick = abrirRelatorio;
$("#btn-relatar2").onclick = abrirRelatorio;
$("#rel-copiar").onclick = async () => { await copiarRelatorio(); $("#rel-copiar").textContent = "Copiado ✓"; setTimeout(() => ($("#rel-copiar").textContent = "Copiar"), 2000); };


// ---------- claro / escuro (botãozinho flutuante) ----------
function aplicarTema(t) {
  document.documentElement.dataset.tema = t;
  localStorage.setItem("tema", t);
  $("#btn-tema").textContent = t === "escuro" ? "☀" : "☾";
  $("#btn-tema").title = t === "escuro" ? "Modo claro" : "Modo escuro";
}
$("#btn-tema").onclick = () => aplicarTema(document.documentElement.dataset.tema === "escuro" ? "claro" : "escuro");
aplicarTema(document.documentElement.dataset.tema);
$("#btn-salvar-perfil").onclick = async () => {
  await api("/api/perfil", { method: "PUT", body: { texto: $("#txt-perfil").value } });
  $("#ajustes").hidden = true;
  status("perfil salvo");
};

// ---------- início ----------
(async () => {
  const ultimo = localStorage.getItem("rid");
  try { if (ultimo) await abrir(ultimo); else await nova(); } catch { await nova(); }
  carregarAssuntos();
})();
