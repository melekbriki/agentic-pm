(function () {
  const style = document.createElement('style');
  style.textContent = `
    #analysis { padding:10px 16px; border-bottom:1px solid var(--line); background:#fbfcff; max-height:42vh; overflow:auto; font-size:14px; }
    #analysis h3 { margin:8px 0 4px; font-size:14px; }
    #analysis .q { margin:10px 0; }
    #analysis textarea { width:100%; font:inherit; padding:6px 8px; border:1px solid var(--line); border-radius:8px; min-height:44px; }
    #analysis table { border-collapse:collapse; width:100%; }
    #analysis td, #analysis th { border:1px solid var(--line); padding:4px 6px; text-align:left; vertical-align:top; }
    #analysis .tag { font-size:12px; color:var(--muted); }
    #analysis ul { margin:2px 0 6px; padding-left:20px; }
  `;
  document.head.append(style);

  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }

  async function sseFetch(path, json, onEvent) {
    const res = await api(path, { method: 'POST', json });
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buffer.indexOf('\n\n')) !== -1) {
        const block = buffer.slice(0, idx); buffer = buffer.slice(idx + 2);
        const ev = /^event: (.*)$/m.exec(block);
        const dt = /^data: (.*)$/m.exec(block);
        if (ev && dt) onEvent(ev[1], JSON.parse(dt[1]));
      }
    }
  }

  function list(title, items) {
    const box = el('div');
    box.append(el('h3', title));
    if (!items.length) { box.append(el('div', '—', 'tag')); return box; }
    const ul = el('ul');
    for (const t of items) ul.append(el('li', t));
    box.append(ul);
    return box;
  }

  function renderProfile(p) {
    const box = $('analysis'); box.classList.remove('hidden'); box.replaceChildren();
    box.append(el('h3', 'Analyse : ' + p.project_name));
    box.append(list('Objectifs', p.goals));
    box.append(list('Personas', p.personas.map((x) => x.name + ' : ' + x.description)));
    box.append(list('Contraintes', p.constraints));
    box.append(list('Hors périmètre', p.out_of_scope));
    box.append(el('h3', `Exigences (${p.requirements.length})`));
    const table = el('table');
    const head = el('tr');
    for (const h of ['ID', 'Type', 'Exigence', 'Source']) head.append(el('th', h));
    table.append(head);
    for (const r of p.requirements) {
      const tr = el('tr');
      for (const v of [r.id, r.kind, r.text, r.section]) tr.append(el('td', v));
      table.append(tr);
    }
    box.append(table);
    box.append(list(`Points encore ouverts (${p.issues.length})`, p.issues.map((i) => `${i.id} [${i.kind}] ${i.description}`)));
  }

  function renderQuestions(questions) {
    const box = $('analysis'); box.classList.remove('hidden'); box.replaceChildren();
    box.append(el('h3', 'Questions de clarification : réponds à celles que tu peux, laisse les autres vides.'));
    const fields = [];
    for (const q of questions) {
      const wrap = el('div', undefined, 'q');
      wrap.append(el('div', `${q.id} — ${q.question}`));
      wrap.append(el('div', q.why_it_matters, 'tag'));
      const ta = el('textarea');
      fields.push([q.id, ta]);
      wrap.append(ta);
      box.append(wrap);
    }
    const send = el('button', 'Envoyer mes réponses', 'primary');
    send.onclick = () => {
      const answers = fields.map(([id, ta]) => ({ question_id: id, answer: ta.value.trim() }));
      box.replaceChildren(el('div', 'Mise à jour du profil avec tes réponses…'));
      runStream(`/threads/${current.id}/analysis/answer`, { answers });
    };
    box.append(send);
  }

  async function runStream(path, body) {
    $('analyze').disabled = true;
    try {
      await sseFetch(path, body, (ev, data) => {
        if (ev === 'progress') $('progress').textContent = 'Analyse : étape « ' + data.node + ' » terminée';
        else if (ev === 'questions') renderQuestions(data.questions);
        else if (ev === 'profile' && data.profile) renderProfile(data.profile);
        else if (ev === 'error') { $('analysis').textContent = data.message; }
      });
    } catch (e) {
      $('analysis').textContent = e.message;
    } finally {
      $('analyze').disabled = false;
      $('progress').textContent = '';
    }
  }

  $('analyze').onclick = () => {
    if (!current) return;
    const box = $('analysis');
    box.classList.remove('hidden');
    box.replaceChildren(el('div', 'Analyse en cours (cela peut prendre une minute)…'));
    runStream(`/threads/${current.id}/analysis/start`, { language: $('lang').value });
  };

  window.onThreadOpened = async function () {
    const box = $('analysis');
    box.classList.add('hidden'); box.replaceChildren();
    $('analyze').disabled = false;
    const st = await (await api(`/threads/${current.id}/analysis`)).json();
    if (st.status === 'waiting_for_answers') renderQuestions(st.questions);
    else if (st.status === 'done') renderProfile(st.profile);
  };

  window.onThreadClosed = function () {
    $('analysis').classList.add('hidden');
    $('analyze').disabled = true;
  };
})();