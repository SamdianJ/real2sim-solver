'use strict';
(() => {
  const el = id => document.getElementById(id);
  const read = id => JSON.parse(el(id).textContent);
  const rubric = read('rubric'), limits = read('limits'), contract = read('contract');
  const bundle = el('bundle'), storage = 'real2sim-evidence-' + rubric.version;
  const steps = rubric.steps, states = rubric.states;
  const checks = Object.assign({}, ...Object.values(steps).map(s => s.requirements));
  const metrics = new Map(Object.entries(checks).map(([q,s]) => [s.metric,q]));
  const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
  const text = v => typeof v === 'string' && v.trim().length > 0;
  const field = (v,k) => Object.hasOwn(v,k);
  const show = data => { bundle.value = JSON.stringify(data,null,2); };

  function https(v) {
    if (!text(v) || !new RegExp(contract.properties.source.pattern).test(v)) return false;
    try {
      const url = new URL(v);
      return !!url.hostname && url.port !== '0';
    } catch { return false; }
  }
  function date(v) {
    if (!text(v) || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(v) || v.startsWith('0000')) return false;
    const day = new Date(v);
    return Number.isFinite(day.getTime()) && day.toISOString().slice(0,10) === v;
  }
  function issues(d) {
    if (!object(d)) return ['Expected a JSON object.'];
    const errors = Object.keys(d).filter(k => !field(contract.properties,k) || k === 'workflow_sha256');
    for (const k of contract.required) {
      const v = d[k], spec = contract.properties[k];
      let valid = text(v);
      if (spec.type === 'array') valid = Array.isArray(v) && v.length && v.every(text) && new Set(v).size === v.length;
      if (spec.enum) valid = spec.enum.includes(v);
      if (k === 'mode') valid = v === 'public';
      if (k === 'rubric_version') valid = v === rubric.version;
      if (k === 'source') valid = https(v);
      if (k === 'id') valid = text(v) && new RegExp(spec.pattern).test(v);
      if (k === 'as_of') valid = date(v);
      if (!valid) errors.push(k);
    }
    return errors;
  }
  function sourceOK(s,d) {
    const keys = contract.$defs.artifact.properties;
    return object(s) && Object.keys(s).every(k => field(keys,k)) &&
      keys.kind.enum.includes(s.kind) && text(s.configuration) && text(s.locator) &&
      s.version === d.version && https(s.url) && https(s.protocol) &&
      object(s.measurements) && Object.keys(s.measurements).length &&
      (!field(s,'reviewer') || text(s.reviewer)) && (!field(s,'reviewed_on') || date(s.reviewed_on)) &&
      (!field(s,'physics_url') || https(s.physics_url)) &&
      (s.kind !== 'expert_review' || (text(s.reviewer) && date(s.reviewed_on) && s.reviewed_on <= d.as_of));
  }
  function conforms(m,rule) {
    const spec = contract.$defs[rule];
    if (!object(m) || !spec.required.every(k => field(m,k))) return false;
    return Object.entries(m).every(([k,v]) => {
      if (!field(spec.properties,k)) return false;
      const t = spec.properties[k];
      if (t.const) return t.const === v;
      if (t.type === 'string') return text(v);
      return (t.type === 'integer' ? Number.isSafeInteger(v) : Number.isFinite(v)) &&
        (t.minimum === undefined || v >= t.minimum) && (t.maximum === undefined || v <= t.maximum) &&
        (t.exclusiveMinimum === undefined || v > t.exclusiveMinimum);
    });
  }
  function judge(rule,m) {
    if (!conforms(m,rule)) return;
    switch (rule) {
      case 'audit':
        if (m.violations > m.tested || m.tested > m.planned) return;
        if (m.violations) return false;
        if (m.tested === m.planned) return true;
        return;
      case 'range':
        if (m.min <= m.max) return m.min <= m.value && m.value <= m.max;
        return;
      case 'speed': return m.candidate_per_s > m.baseline_per_s;
      case 'updates':
        if (m.verified_updates <= m.updates) return m.updates > 0 && m.updates === m.verified_updates;
        return;
      case 'scale': return ['worlds','steps','seeds'].every(k => m[k] >= limits[k]);
      case 'stability':
        if (m.stops > m.attempts || m.recovered > m.steps) return;
        if (m.stops || m.invalid_used || m.memory_growth_mib > 0 || m.recovered / m.steps >= limits.recovery_lt) return false;
        if (Object.keys(rubric.rules.stability.fields).every(k => field(m,k))) return true;
        return;
      case 'policy':
        if (m.success + m.invalid > m.episodes || m.baseline_success + m.baseline_invalid > m.episodes) return;
        return m.success > m.baseline_success && m.success / m.episodes >= m.min_rate;
    }
  }
  function evaluate(d,warnings) {
    const rows = Object.fromEntries(Object.keys(checks).map(q => [q,{status:'none',notes:[]}]));
    if (!d) return rows;
    if (!Array.isArray(d.evidence ?? []) || d.evidence === null) {
      warnings.push('Expected a list of evidence records.');
      return rows;
    }
    for (const [i,s] of (d.evidence || []).entries()) {
      const id = 'E' + (i+1);
      if (!sourceOK(s,d)) {
        warnings.push(id + ' · Unrecognized source, review or version.');
        continue;
      }
      for (const [name,m] of Object.entries(s.measurements)) {
        const q = metrics.get(name), spec = checks[q];
        const compatible = spec?.kinds.includes(s.kind) && (q !== '14.4' || https(s.physics_url));
        const value = compatible ? judge(spec.rule,m) : undefined;
        if (value === undefined) {
          warnings.push(id + ' · ' + name + ' lacks compatible evidence or complete limits.');
          continue;
        }
        const row = rows[q];
        row.status = value && row.status !== 'fail' ? 'pass' : 'fail';
        row.notes.push(id + ' · ' + s.configuration + ' · ' + JSON.stringify(m));
      }
    }
    return rows;
  }
  function render(rows) {
    const preview = el('preview'), counts = {pass:0,fail:0,none:0};
    preview.replaceChildren();
    for (const [name,ids] of Object.entries(rubric.phases)) {
      const title = document.createElement('strong');
      preview.append(title);
      let total = 0;
      for (const n of ids) {
        let passed = 0;
        for (const q of Object.keys(steps[n].requirements)) {
          const row = rows[q], state = states[row.status];
          const container = el('result-'+q), label = container.querySelector('.state');
          label.className = 'state ' + row.status;
          label.textContent = state.label;
          container.querySelector('.readout').textContent = row.notes.join(' / ');
          counts[row.status]++;
          passed += state.points;
        }
        total += passed;
        const section = el('inspection-'+n);
        section.querySelector('summary b').textContent = passed + '/4';
        const jump = document.createElement('button');
        jump.textContent = n + ' · ' + 25*passed + '%';
        jump.onclick = () => {section.open = true; section.scrollIntoView();};
        preview.append(jump);
      }
      title.textContent = name + ' · ' + total + '/' + 4*ids.length;
    }
    const covered = counts.pass + counts.fail;
    el('coverage').textContent = 'Evidence ' + covered + '/56 · ' + (covered*100/56).toFixed(1) + '%';
    el('counts').textContent = counts.pass + ' passed · ' + counts.fail + ' failed · ' + counts.none + ' none';
  }
  function update() {
    let doc, problems;
    try { doc = JSON.parse(bundle.value); problems = issues(doc); }
    catch { problems = ['JSON syntax']; }
    const valid = !problems.length, warnings = [];
    render(evaluate(valid ? doc : null,warnings));
    el('issues').textContent = valid ? '' : 'Check ' + problems.join(', ') + '.';
    el('destination').textContent = 'evaluations/' + (valid ? doc.id : 'ID') + '.json';
    el('warnings').hidden = !warnings.length;
    el('warnings').querySelector('summary').textContent = warnings.length + ' recognition warnings';
    el('warnings').querySelector('ul').replaceChildren(...warnings.map(w => {
      const li = document.createElement('li');
      li.textContent = w;
      return li;
    }));
    el('preflight').textContent = !valid ? 'Complete the case information' :
      warnings.length ? 'Unrecognized evidence contributes zero' : 'Ready to export';
    el('export').disabled = !valid;
    try {
      localStorage.setItem(storage,bundle.value);
      el('saved').textContent = 'Local draft saved';
    } catch { el('saved').textContent = 'Local storage unavailable'; }
    return valid ? doc : null;
  }
  function replace(data,message) {
    show(data);
    update();
    el('notice').textContent = message;
  }
  function canReplace() {
    return bundle.value === JSON.stringify(read('template'),null,2) || confirm('Replace this local draft? Export any evidence you want to keep first.');
  }
  el('demo').onclick = () => {
    if (canReplace()) replace(read('example'),'Synthetic example. Only 3 of 10 interventions were tested, so this metric stays None.');
  };
  el('clear').onclick = () => {
    if (confirm('Clear the draft on this device?')) replace(read('template'),'New draft.');
  };
  bundle.oninput = () => {el('notice').textContent=''; update();};
  el('import').onchange = async event => {
    const file = event.target.files[0];
    if (!file) return;
    if (!canReplace()) {event.target.value = ''; return;}
    bundle.value = await file.text();
    const valid = update();
    el('notice').textContent = valid ? 'Imported ' + valid.id : 'Bundle could not be scored. Check the v2 public format.';
    event.target.value = '';
  };
  el('append').onchange = async event => {
    const files = [...event.target.files];
    event.target.value = '';
    let doc;
    try {doc = JSON.parse(bundle.value);} catch {}
    if (!object(doc) || (field(doc,'evidence') && !Array.isArray(doc.evidence))) {
      el('notice').textContent = 'Start from a bundle with an evidence array.';
      return;
    }
    doc.evidence ??= [];
    const unreadable = [];
    for (const file of files) {
      try {
        const record = JSON.parse(await file.text());
        doc.evidence = doc.evidence.concat(record);
      } catch {unreadable.push(file.name);}
    }
    replace(doc,unreadable.length ? 'None · 无 — unreadable files: ' + unreadable.join(', ') : 'Evidence added.');
  };
  el('export').onclick = () => {
    const doc = update();
    if (!doc) return;
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(doc,null,2)+'\n'],{type:'application/json'}));
    link.download = doc.id + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href),1000);
  };
  try {bundle.value = localStorage.getItem(storage) || '';} catch {}
  if (!bundle.value) show(read('template'));
  update();
})();
