'use strict';
(() => {
  const one = selector => document.querySelector(selector);
  const all = selector => [...document.querySelectorAll(selector)];
  const rubric = JSON.parse(one('#rubric').textContent);
  const groups = Object.values(rubric.steps);
  const questions = Object.assign({}, ...groups.map(g => g.questions));
  const fields = all('[data-field]');
  const checks = all('[data-q]');
  const step = one('#select-step');
  const storage = 'real2sim-public-' + rubric.version;
  const list = ['mechanisms','solvers'];
  const types = [...one('#source-template').content.querySelector('select').options].map(o => o.value);
  const text = value => typeof value === 'string';
  const unique = values => new Set(values).size === values.length;
  const strings = values => Array.isArray(values) && values.every(text) && unique(values);
  const keys = (data, names) => data && Object.keys(data).length === names.length && names.every(k => Object.hasOwn(data,k));
  const prefix = {mode:'public',rubric_version:rubric.version};

  function compatible(d) {
    return keys(d, [...Object.keys(prefix), 'answers','sources', ...fields.map(el => el.dataset.field)]) &&
      d.mode === prefix.mode && d.rubric_version === prefix.rubric_version &&
      ['self','third_party'].includes(d.attribution) &&
      fields.every(el => list.includes(el.dataset.field) ? strings(d[el.dataset.field]) : text(d[el.dataset.field])) &&
      Array.isArray(d.sources) && d.sources.every(s => keys(s,['id','kind','url','locator']) &&
        text(s.id) && /^[a-zA-Z0-9][a-zA-Z0-9_.-]*$/.test(s.id) && types.includes(s.kind) && text(s.url) && text(s.locator)) &&
      unique(d.sources.map(s => s.id)) && keys(d.answers,Object.keys(questions)) &&
      Object.values(d.answers).every(a => keys(a,['status','reason','action','evidence_ids']) &&
        text(a.status) && Object.hasOwn(rubric.states,a.status) && text(a.reason) && text(a.action) &&
        strings(a.evidence_ids) && a.evidence_ids.every(id => d.sources.some(s => s.id === id)));
  }

  function sources() {
    return all('.reference').map(row => ({
      id:row.dataset.id, kind:row.querySelector('select').value,
      url:row.querySelector('[type=url]').value.trim(), locator:row.querySelector('[type=text]').value.trim()
    }));
  }
  function addSource(s) {
    const row = one('#source-template').content.firstElementChild.cloneNode(true);
    let i = 1;
    const ids = sources().map(r => r.id);
    while (ids.includes('S'+i)) i++;
    row.dataset.id = s?.id || 'S'+i;
    row.querySelector('strong').textContent = row.dataset.id;
    if (s) {
      row.querySelector('select').value = s.kind;
      row.querySelector('[type=url]').value = s.url;
      row.querySelector('[type=text]').value = s.locator;
    }
    row.querySelector('button').onclick = () => {
      if (all('fieldset input:checked').some(el => el.value === row.dataset.id) &&
          !confirm('Remove this source and its references from every check?')) return;
      row.remove();
      refreshReferences();
      update();
    };
    one('#source-list').append(row);
  }
  function selected(el) {
    return [...el.querySelectorAll('input:checked')].map(box => box.value);
  }
  function refreshReferences(answers) {
    const refs = sources();
    for (const el of checks) {
      const ids = answers ? answers[el.dataset.q].evidence_ids : selected(el);
      const area = el.querySelector('fieldset div');
      area.replaceChildren();
      for (const ref of refs) {
        const label = document.createElement('label');
        const box = document.createElement('input');
        box.type = 'checkbox';
        box.value = ref.id;
        box.checked = ids.includes(ref.id);
        label.append(box, ref.id + ' · ' + ref.kind.replaceAll('_',' ') + ' · ' + ref.locator);
        area.append(label);
      }
    }
  }
  function record() {
    const d = {...prefix, sources:sources(), answers:{}};
    for (const field of fields) {
      const key = field.dataset.field;
      d[key] = list.includes(key) ? field.value.split(',').map(s => s.trim()).filter(Boolean) : field.value.trim();
    }
    for (const el of checks) {
      const [reason,action] = el.querySelectorAll('textarea');
      d.answers[el.dataset.q] = {
        status:el.querySelector('select').value, reason:reason.value.trim(),
        action:action.value.trim(), evidence_ids:selected(el)
      };
    }
    return d;
  }
  function https(link) {
    try {
      const url = new URL(link);
      return /^https:\/\/[^\s/@?#\\]+(?:[/?#][^\s\\]*)?$/.test(link) && !!url.hostname && url.port !== '0';
    } catch { return false; }
  }
  function validate(d) {
    const issues = [];
    for (const field of fields) {
      const key = field.dataset.field, v = d[key];
      if (!v.length || (key === 'id' && !/^[A-Z][A-Z0-9-]*[0-9]$/.test(v)) ||
          (key === 'source' && !https(v)) || (list.includes(key) && !unique(v))) {
        issues.push('Check ' + field.parentElement.firstChild.textContent);
      }
    }
    if (!d.sources.length) issues.push('Add a public source');
    const valid = new Map();
    for (const s of d.sources) {
      if (!https(s.url) || !s.locator) issues.push(s.id + ' needs an HTTPS URL and location');
      else valid.set(s.id,s.kind);
    }
    for (const el of checks) {
      const q = el.dataset.q, a = d.answers[q], kind = questions[q].kind;
      const refs = a.evidence_ids.map(id => valid.get(id));
      let problem = '';
      if (a.status !== 'pending' && !a.reason) problem = 'Provide a reason.';
      else if (['fail','missing'].includes(a.status) && !a.action) problem = 'Suggest an improvement.';
      else if (rubric.states[a.status].covered && (!refs.length || refs.includes(undefined) || (kind && !refs.includes(kind)))) {
        problem = 'Cite valid evidence' + (kind ? ' of type ' + kind.replaceAll('_',' ') : '') + '.';
      }
      el.querySelector('.problem').textContent = problem;
      if (problem) issues.push(q + ' · ' + problem);
    }
    return issues;
  }
  function showStep(n,scroll=false) {
    step.value = n;
    all('[data-panel]').forEach(el => el.hidden = el.dataset.panel !== n);
    one('#prev').disabled = step.selectedIndex === 0;
    one('#next').disabled = step.selectedIndex === groups.length-1;
    if (scroll) one('#checks').scrollIntoView();
  }
  function jump(parent,label,n) {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.onclick = () => showStep(n,true);
    parent.append(b);
  }
  function update() {
    const d = record(), issues = validate(d);
    one('#issues').textContent = '';
    one('#destination').textContent = 'evaluations/' + (d.id || 'ID') + '.json';
    one('#preflight').textContent = issues.length ? issues.length + ' corrections needed' : 'Ready to export';
    const preview = one('#preview'), gaps = one('#gap-list');
    preview.replaceChildren();
    gaps.replaceChildren();
    let covered = 0;
    for (const [name,ids] of Object.entries(rubric.phases)) {
      const title = document.createElement('strong');
      preview.append(title);
      let total = 0;
      for (const n of ids) {
        let points = 0;
        for (const q of Object.keys(rubric.steps[n].questions)) {
          const status = d.answers[q].status;
          const invalid = one('[data-q="'+q+'"] .problem').textContent;
          const outcome = rubric.states[invalid ? 'pending' : status];
          points += outcome.points;
          covered += outcome.covered;
          if (!outcome.points) jump(gaps,q + ' ' + (invalid ? 'incomplete' : status),n);
        }
        total += points;
        jump(preview,n + ' · ' + (25*points) + '%',n);
      }
      title.textContent = name + ' · ' + total + '/' + (4*ids.length);
    }
    one('#coverage').textContent = 'Evidence ' + covered + '/56 · ' + (100*covered/56).toFixed(1) + '%';
    one('#gaps').textContent = gaps.childElementCount + ' open checks';
    try {
      localStorage.setItem(storage,JSON.stringify(d));
      one('#saved').textContent = 'Draft saved on this device';
    } catch { one('#saved').textContent = 'Local storage unavailable. Export before leaving.'; }
    return {d,issues};
  }
  function load(d) {
    if (d && !compatible(d)) throw Error('Unsupported record');
    for (const field of fields) {
      const value = d?.[field.dataset.field];
      field.value = Array.isArray(value) ? value.join(', ') : value || (field.tagName === 'SELECT' ? 'third_party' : '');
    }
    one('#source-list').replaceChildren();
    if (d) d.sources.forEach(addSource);
    else addSource();
    for (const el of checks) {
      const a = d?.answers[el.dataset.q];
      el.querySelector('select').value = a?.status || 'pending';
      const [reason,action] = el.querySelectorAll('textarea');
      reason.value = a?.reason || '';
      action.value = a?.action || '';
    }
    refreshReferences(d?.answers);
    showStep('01');
    update();
  }
  one('#add').onclick = () => { addSource(); refreshReferences(); update(); };
  one('#source-list').oninput = () => refreshReferences();
  one('#editor').oninput = update;
  step.onchange = () => showStep(step.value);
  one('#prev').onclick = () => showStep(step.options[step.selectedIndex-1].value,true);
  one('#next').onclick = () => showStep(step.options[step.selectedIndex+1].value,true);
  one('#clear').onclick = () => {
    if (confirm('Replace this local draft with an empty assessment?')) {
      load();
      one('#notice').textContent = 'New draft started.';
    }
  };
  one('#import').onchange = async event => {
    const input = event.target;
    if (!input.files.length) return;
    try {
      const d = JSON.parse(await input.files[0].text());
      if (!d) throw Error('Empty input');
      load(d);
      one('#notice').textContent = 'Imported ' + d.id + ' into the local draft.';
    } catch { one('#notice').textContent = 'Import failed. Check the public JSON format, IDs and rubric version.'; }
    input.value = '';
  };
  one('#editor').onsubmit = event => {
    event.preventDefault();
    const {d,issues} = update();
    if (issues.length) {
      one('#issues').textContent = issues.join(' · ');
      return;
    }
    const url = URL.createObjectURL(new Blob([JSON.stringify(d,null,2)+'\n'], {type:'application/json'}));
    const link = document.createElement('a');
    link.href = url;
    link.download = d.id + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url),1000);
  };
  try { load(JSON.parse(localStorage.getItem(storage))); }
  catch { load(); one('#notice').textContent = 'Could not restore this browser draft.'; }
})();
