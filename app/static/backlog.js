(function () {
  "use strict";

  const POINTS = [1, 2, 3, 5, 8, 13];
  const PRIORITIES = ["must", "should", "could", "wont"];
  const STATUS_LABEL = { pending: "à valider", approved: "approuvé", rejected: "rejeté" };

  let threadId = null;
  let backlog = null;
  let busy = false;
  let progress = "";
  let message = "";
  let editing = null;
  let chatBusy = false;
  let chatReply = "";
  let chatOps = [];
  let exportApproved = false;
  const drafts = {};
  const openIds = new Set();

  // ---------- styles ----------
  const style = document.createElement("style");
  style.textContent = `
  .bl-panel{margin:1rem 0;padding:1rem;border:1px solid rgba(128,128,128,.35);border-radius:8px}
  .bl-bar{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap}
  .bl-stats{font-size:.85rem;opacity:.8;margin:.5rem 0}
  .bl-epic{margin:.75rem 0;border:1px solid rgba(128,128,128,.3);border-radius:6px;padding:.4rem .6rem}
  .bl-epic>summary{font-weight:600;cursor:pointer}
  .bl-item{margin:.4rem 0 .4rem .8rem;border-left:3px solid rgba(128,128,128,.4);padding:.2rem .6rem}
  .bl-item.bl-approved{border-left-color:#2e9e5b}
  .bl-item.bl-rejected{border-left-color:#c0392b;opacity:.6}
  .bl-item>summary{cursor:pointer}
  .bl-id{font-family:monospace;font-weight:600;margin-right:.4rem}
  .bl-badge{display:inline-block;font-size:.72rem;padding:0 .45rem;border-radius:999px;border:1px solid rgba(128,128,128,.5);margin-right:.3rem}
  .bl-bad{color:#c0392b;border-color:#c0392b}
  .bl-warn{color:#b9770e;border-color:#b9770e}
  .bl-ok{color:#2e9e5b;border-color:#2e9e5b}
  .bl-actions{display:flex;gap:.4rem;flex-wrap:wrap;margin:.5rem 0}
  .bl-form{display:grid;gap:.5rem;margin:.5rem 0}
  .bl-form label{display:grid;gap:.15rem;font-size:.85rem}
  .bl-msg{color:#c0392b;margin:.5rem 0}
  .bl-progress{font-size:.9rem;opacity:.8;margin:.5rem 0}
  .bl-panel ul{margin:.3rem 0 .3rem 1.2rem;padding:0}
  .bl-neg{color:#b9770e}
  .bl-panel p{margin:.3rem 0}
  .bl-chat{display:flex;gap:.4rem;margin:.6rem 0}
  .bl-chat input{flex:1;font:inherit;padding:6px 8px;border:1px solid rgba(128,128,128,.4);border-radius:8px}
  .bl-reply{background:rgba(59,91,219,.08);padding:.5rem .7rem;border-radius:8px;margin:.4rem 0}
  `;
  document.head.append(style);

  // ---------- helpers ----------
  function el(tag, props, ...kids) {
    const n = document.createElement(tag);
    let value;
    for (const [k, v] of Object.entries(props || {})) {
      if (k === "class") n.className = v;
      else if (k === "value") value = v;
      else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
      else if (v !== null && v !== undefined && v !== false) n.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) {
      if (kid === null || kid === undefined || kid === false) continue;
      n.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    if (value !== undefined) n.value = value;
    return n;
  }

  function btn(label, onclick, disabled) {
    return el("button", { type: "button", onclick, disabled: !!disabled }, label);
  }

  function getToken() {
    const re = /eyJ[\w-]+\.[\w-]+\.[\w-]+/;
    for (const store of [window.localStorage, window.sessionStorage]) {
      try {
        for (let i = 0; i < store.length; i++) {
          const m = (store.getItem(store.key(i)) || "").match(re);
          if (m) return m[0];
        }
      } catch (e) { /* stockage inaccessible */ }
    }
    return null;
  }

  async function api(path, options) {
    const token = getToken();
    if (!token) throw new Error("Jeton de connexion introuvable dans le navigateur.");
    return fetch(path, {
      ...(options || {}),
      headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    });
  }

  async function errorText(res) {
    try {
      const j = await res.json();
      const d = j.detail;
      if (typeof d === "string") return d;
      if (Array.isArray(d)) return d.map((x) => x.message || x.msg || JSON.stringify(x)).join(" ; ");
    } catch (e) { /* pas de JSON */ }
    return "Erreur " + res.status;
  }

  async function readSSE(res, onEvent) {
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const block = buf.slice(0, i);
        buf = buf.slice(i + 2);
        let event = "message";
        let data = "";
        for (const line of block.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) data += line.slice(5).trim();
        }
        if (data) onEvent(event, JSON.parse(data));
      }
    }
  }

  // ---------- actions ----------
  function setBacklog(b) {
    backlog = b;
    if (b) b.epics.forEach((e) => openIds.add(e.id));
  }

  async function load() {
    const tid = threadId;
    try {
      const res = await api(`/threads/${tid}/backlog`);
      if (!res.ok) throw new Error(await errorText(res));
      const j = await res.json();
      if (tid !== threadId) return;
      setBacklog(j.status === "ready" ? j.backlog : null);
    } catch (e) {
      message = e.message;
    }
    render();
  }

  async function generate() {
    if (busy) return;
    if (backlog && !confirm("Régénérer remplace le backlog actuel (tu pourras l'annuler ensuite). Continuer ?")) return;
    busy = true;
    message = "";
    chatReply = "";
    chatOps = [];
    progress = "Démarrage…";
    render();
    const tid = threadId;
    try {
      const lang = (document.getElementById("lang") || {}).value === "English" ? "English" : "French";
      const res = await api(`/threads/${tid}/backlog/generate`, {
        method: "POST",
        body: JSON.stringify({ language: lang }),
      });
      if (!res.ok) throw new Error(await errorText(res));
      await readSSE(res, (event, data) => {
        if (event === "progress") { progress = data.step; render(); }
        else if (event === "done") { if (tid === threadId) setBacklog(data.backlog); }
        else if (event === "error") throw new Error(data.message);
      });
    } catch (e) {
      message = e.message;
    } finally {
      busy = false;
      progress = "";
      render();
    }
  }

  async function patch(itemId, body) {
    message = "";
    try {
      const res = await api(`/threads/${threadId}/backlog/items/${encodeURIComponent(itemId)}`, {
        method: "PATCH",
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        message = itemId + " : " + (await errorText(res));
        render();
        return false;
      }
      const j = await res.json();
      backlog = j.backlog;
      if (j.skipped && j.skipped.length) {
        message = "Non approuvé (problème qualité à corriger) : " + j.skipped.join(", ");
      }
      render();
      return true;
    } catch (e) {
      message = e.message;
      render();
      return false;
    }
  }

  async function askChat(text) {
    if (chatBusy || !text.trim()) return;
    chatBusy = true;
    message = "";
    chatReply = "";
    chatOps = [];
    render();
    try {
      const res = await api(`/threads/${threadId}/backlog/chat`, {
        method: "POST",
        body: JSON.stringify({ message: text }),
      });
      if (!res.ok) throw new Error(await errorText(res));
      const j = await res.json();
      backlog = j.backlog;
      chatReply = j.reply;
      chatOps = j.operations || [];
    } catch (e) {
      message = e.message;
    } finally {
      chatBusy = false;
      render();
    }
  }

  async function undo() {
    if (chatBusy) return;
    message = "";
    chatReply = "";
    chatOps = [];
    try {
      const res = await api(`/threads/${threadId}/backlog/undo`, { method: "POST" });
      if (!res.ok) throw new Error(await errorText(res));
      const j = await res.json();
      backlog = j.backlog;
      chatReply = "Dernière modification annulée (clique à nouveau pour la rétablir).";
    } catch (e) {
      message = e.message;
    }
    render();
  }

  // ---------- affichage ----------
    async function download(fmt) {
    message = "";
    try {
      const res = await api(
        `/threads/${threadId}/backlog/export?format=${fmt}&approved_only=${exportApproved}`
      );
      if (!res.ok) throw new Error(await errorText(res));
      const blob = await res.blob();
      const ext = fmt === "markdown" ? "md" : fmt;
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "backlog" + (exportApproved ? "-approuve" : "") + "." + ext;
      document.body.append(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      message = e.message;
      render();
    }
  }

  // ---------- affichage ----------
  function allItems(b) {
    const items = [];
    for (const e of b.epics) items.push(...e.stories, ...e.technical_items);
    items.push(...b.spikes);
    return items;
  }

  function statsLine(b) {
    const items = allItems(b);
    const count = (s) => items.filter((i) => i.status === s).length;
    const kept = items.filter((i) => i.status !== "rejected");
    const pts = kept.reduce((a, i) => a + i.story_points, 0);
    const ptsOk = items.filter((i) => i.status === "approved").reduce((a, i) => a + i.story_points, 0);
    const stories = b.epics.reduce((a, e) => a + e.stories.length, 0);
    return `${stories} stories · ${items.length} éléments · ${pts} points retenus (${ptsOk} approuvés) · à valider : ${count("pending")} · approuvés : ${count("approved")} · rejetés : ${count("rejected")}`;
  }

  function trackOpen(details, id) {
    if (openIds.has(id)) details.open = true;
    details.addEventListener("toggle", () => {
      if (details.open) openIds.add(id);
      else openIds.delete(id);
    });
  }

  function chatBox() {
    const input = el("input", {
      type: "text",
      placeholder: "Demande une modification : « découpe US-004 en deux », « fusionne US-001 et US-007 »…",
      disabled: chatBusy,
    });
    const form = el("form", {
      class: "bl-chat",
      onsubmit: (ev) => {
        ev.preventDefault();
        const t = input.value;
        input.value = "";
        askChat(t);
      },
    },
      input,
      el("button", { type: "submit", disabled: chatBusy }, chatBusy ? "…" : "Envoyer"),
      btn("↶ Annuler / rétablir", undo, chatBusy));
    return form;
  }

  function editForm(item, isStory) {
    const draft = drafts[item.id] || {};
    const inputs = {};
    const val = (k) => (draft[k] !== undefined ? draft[k] : item[k]);
    const text = (k, label) => {
      inputs[k] = el("input", { type: "text", value: val(k) });
      return el("label", {}, label, inputs[k]);
    };
    const area = (k, label) => {
      inputs[k] = el("textarea", { rows: 3, value: val(k) });
      return el("label", {}, label, inputs[k]);
    };
    const rows = [text("title", "Titre")];
    if (isStory) {
      rows.push(text("persona", "Persona (qui ?)"));
      rows.push(text("goal", "Objectif (verbe à l'infinitif)"));
      rows.push(text("benefit", "Bénéfice"));
    } else {
      rows.push(area("description", "Description"));
    }
    inputs.story_points = el("select", { value: String(val("story_points")) },
      POINTS.map((p) => el("option", { value: String(p) }, p)));
    inputs.priority = el("select", { value: val("priority") },
      PRIORITIES.map((p) => el("option", { value: p }, p)));
    rows.push(el("label", {}, "Points", inputs.story_points));
    rows.push(el("label", {}, "Priorité (MoSCoW)", inputs.priority));
    rows.push(area("justification", "Justification"));

    const collect = () => {
      const out = {};
      for (const k of Object.keys(inputs)) out[k] = inputs[k].value;
      out.story_points = Number(out.story_points);
      return out;
    };
    return el("div", { class: "bl-form" }, rows,
      el("div", { class: "bl-actions" },
        btn("Enregistrer", async () => {
          const values = collect();
          drafts[item.id] = values;
          if (await patch(item.id, { fields: values })) {
            delete drafts[item.id];
            editing = null;
            render();
          }
        }),
        btn("Annuler", () => { delete drafts[item.id]; editing = null; render(); })));
  }

  function itemView(item, isStory) {
    const out = [];
    const reqs = (item.source_requirements || []).join(", ") || "—";
    const secs = item.sections && item.sections.length ? " · Sections : " + item.sections.join(" ; ") : "";
    out.push(el("p", {}, el("b", {}, "Exigences : "), reqs, secs));
    if (!isStory && item.description) out.push(el("p", {}, item.description));
    if (item.justification) out.push(el("p", {}, el("b", {}, "Justification : "), item.justification));
    if (isStory) {
      out.push(el("b", {}, "Critères d'acceptation"));
      out.push(el("ul", {}, item.acceptance_criteria.map((c) =>
        el("li", { class: c.kind === "negative" ? "bl-neg" : "" },
          c.kind === "negative" ? el("b", {}, "Cas négatif — ") : null,
          "Étant donné ", c.given, ", quand ", c.when, ", alors ", c.then))));
      if (item.sub_tasks && item.sub_tasks.length) {
        out.push(el("b", {}, "Sous-tâches"));
        out.push(el("ul", {}, item.sub_tasks.map((t) => el("li", {}, t))));
      }
    }
    const flags = item.flags || [];
    if (flags.length) {
      out.push(el("ul", {}, flags.map((f) =>
        el("li", { class: f.startsWith("problem") ? "bl-bad" : "bl-warn" }, f))));
    }
    out.push(el("div", { class: "bl-actions" },
      item.status !== "approved" ? btn("Approuver", () => patch(item.id, { status: "approved" })) : null,
      item.status !== "rejected" ? btn("Rejeter", () => patch(item.id, { status: "rejected" })) : null,
      item.status !== "pending" ? btn("Remettre à valider", () => patch(item.id, { status: "pending" })) : null,
      btn("Éditer", () => { editing = item.id; openIds.add(item.id); render(); })));
    return out;
  }

  function itemCard(item, isStory) {
    const flags = item.flags || [];
    const hasProblem = flags.some((f) => f.startsWith("problem"));
    const hasWarn = flags.some((f) => f.startsWith("warning"));
    const statusClass = item.status === "approved" ? "bl-ok" : item.status === "rejected" ? "bl-bad" : "";
    const card = el("details", { class: "bl-item bl-" + item.status },
      el("summary", {},
        el("span", { class: "bl-id" }, item.id),
        el("span", { class: "bl-badge " + statusClass }, STATUS_LABEL[item.status]),
        el("span", { class: "bl-badge" }, item.story_points + " pts"),
        el("span", { class: "bl-badge" }, item.priority),
        hasProblem ? el("span", { class: "bl-badge bl-bad" }, "à corriger") : null,
        !hasProblem && hasWarn ? el("span", { class: "bl-badge bl-warn" }, "à vérifier") : null,
        isStory ? item.statement : item.title),
      editing === item.id ? editForm(item, isStory) : itemView(item, isStory));
    trackOpen(card, item.id);
    return card;
  }

  function epicCard(e) {
    const card = el("details", { class: "bl-epic" },
      el("summary", {},
        el("span", { class: "bl-id" }, e.id), e.title, ` (${e.stories.length} stories)`),
      e.description ? el("p", {}, e.description) : null,
      el("p", {}, el("b", {}, "Exigences : "), e.source_requirements.join(", ")),
      el("div", { class: "bl-actions" },
        btn("Tout approuver", () => patch(e.id, { status: "approved" })),
        btn("Tout rejeter", () => patch(e.id, { status: "rejected" }))),
      e.stories.map((s) => itemCard(s, true)),
      e.technical_items.map((t) => itemCard(t, false)));
    trackOpen(card, e.id);
    return card;
  }

  const panel = el("section", { id: "backlog", class: "bl-panel", hidden: true });

  function render() {
    panel.replaceChildren();
    if (!threadId) { panel.hidden = true; return; }
    panel.hidden = false;
        const bar = el("div", { class: "bl-bar" },
      el("h3", { style: "margin:0" }, "Backlog produit"),
      btn(backlog ? "Régénérer le backlog" : "Générer le backlog", generate, busy));
    if (backlog) {
      bar.append(
        el("span", { class: "bl-badge" }, "Exporter"),
        btn("JSON", () => download("json")),
        btn("CSV", () => download("csv")),
        btn("Markdown", () => download("markdown")),
        el("label", { style: "font-size:.85rem" },
          el("input", {
            type: "checkbox",
            checked: exportApproved,
            onchange: (ev) => { exportApproved = ev.target.checked; },
          }),
          " approuvés seulement"));
    }
    panel.append(bar);
    if (progress) panel.append(el("div", { class: "bl-progress" }, "⏳ " + progress + "…"));
    if (message) panel.append(el("div", { class: "bl-msg" }, message));
    if (!backlog) {
      if (!busy) {
        panel.append(el("p", {}, "Aucun backlog. Termine d'abord l'analyse de cette conversation, puis clique sur « Générer le backlog »."));
      }
      return;
    }
    panel.append(chatBox());
    if (chatBusy) panel.append(el("div", { class: "bl-progress" }, "⏳ L'assistant prépare la modification…"));
    if (chatReply) {
      panel.append(el("div", { class: "bl-reply" },
        chatReply,
        chatOps.length ? el("ul", {}, chatOps.map((o) => el("li", {}, o))) : null));
    }
    panel.append(el("p", {}, el("b", {}, backlog.project_name)));
    panel.append(el("div", { class: "bl-stats" }, statsLine(backlog)));
    backlog.epics.forEach((e) => panel.append(epicCard(e)));
    if (backlog.spikes.length) {
      panel.append(el("h4", {}, "Spikes (investigations limitées dans le temps)"));
      backlog.spikes.forEach((s) => panel.append(itemCard(s, false)));
    }
    if (backlog.guidelines_used && backlog.guidelines_used.length) {
      panel.append(el("p", { class: "bl-stats" }, "Guides Scrum utilisés : " + backlog.guidelines_used.join(" · ")));
    }
  }

  // ---------- liaison avec la page ----------
  function setThread(id) {
    threadId = id || null;
    backlog = null;
    message = "";
    progress = "";
    editing = null;
    chatReply = "";
    chatOps = [];
    render();
    if (threadId) load();
  }

  function idOf(arg) {
    if (typeof arg === "string") return arg;
    if (arg && (arg.id || arg.thread_id)) return arg.id || arg.thread_id;
    return null;
  }

  function wrapHook(name, fn) {
    const cur = window[name];
    if (typeof cur === "function" && cur.__bl) return;
    const wrapped = function (...args) {
      const r = typeof cur === "function" ? cur.apply(this, args) : undefined;
      fn(...args);
      return r;
    };
    wrapped.__bl = true;
    window[name] = wrapped;
  }

  function install() {
    wrapHook("onThreadOpened", (a) => setThread(idOf(a)));
    wrapHook("onThreadClosed", () => setThread(null));
  }

  function mount() {
    const anchor = document.getElementById("analysis");
    if (anchor) anchor.insertAdjacentElement("afterend", panel);
    else document.body.append(panel);
    install();
    setInterval(install, 500);
  }

  window.BacklogUI = { open: setThread };

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mount);
  else mount();
})();