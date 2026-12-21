'use strict';
const menu = document.querySelector('#menu');
const nav = document.querySelector('#nav');
function toggleMenu(open) {
  menu.setAttribute('aria-expanded', String(open));
  nav.classList.toggle('shown', open);
}
menu.onclick = () => toggleMenu(!nav.classList.contains('shown'));
nav.onclick = () => toggleMenu(false);

function showSection() {
  const target = document.getElementById(location.hash.slice(1));
  const step = target?.dataset.guide || '01';
  document.querySelectorAll('[data-guide]').forEach(el => el.hidden = el.dataset.guide !== step);
  document.querySelectorAll('[data-stage]').forEach(el => {
    if (el.dataset.stage === step) el.setAttribute('aria-current', 'step');
    else el.removeAttribute('aria-current');
  });
  const panel = target?.closest('details.finding');
  if (panel) panel.open = true;
  if (panel || target?.dataset.guide) target.scrollIntoView();
}
window.addEventListener('hashchange', showSection);
showSection();

for (const film of document.querySelectorAll('.case-film')) {
  const panels = film.querySelectorAll('[data-film-panel]');
  const modes = film.querySelectorAll('[data-film-mode]');
  for (const button of modes) {
    button.onclick = () => {
      for (const b of modes) b.setAttribute('aria-pressed', String(b === button));
      for (const panel of panels) {
        panel.hidden = panel.dataset.filmPanel !== button.dataset.filmMode;
        const movie = panel.querySelector('video');
        if (panel.hidden) movie.pause();
        else if (movie.preload === 'none') movie.preload = 'metadata';
      }
    };
  }
  const video = film.querySelector('video');
  const chapters = [...film.querySelectorAll('[data-seek]')];
  for (const button of chapters) {
    button.onclick = () => {
      video.currentTime = Number(button.dataset.seek);
      video.play().catch(() => {});
    };
  }
  if (chapters.length) video.ontimeupdate = () => {
    const active = chapters.filter(b => Number(b.dataset.seek) <= video.currentTime).pop();
    for (const b of chapters) b.setAttribute('aria-current', String(b === active));
  };
}

const filters = document.querySelector('#filters');
if (filters) {
  const demo = document.querySelector('.rebound-demo');
  const narrow = matchMedia('(max-width: 920px)');
  demo.open = !narrow.matches;
  narrow.onchange = () => demo.open = !narrow.matches;
  const picker = document.querySelector('.case-picker');
  const picks = [...picker.querySelectorAll('button')];
  const cardFor = pick => document.getElementById(pick.getAttribute('aria-controls'));
  function selectCase(selected) {
    for (const pick of picks) {
      const card = cardFor(pick);
      pick.setAttribute('aria-pressed', String(pick === selected));
      card.hidden = pick !== selected;
      if (card.hidden) {
        for (const video of card.querySelectorAll('video')) video.pause();
      } else {
        card.querySelector('figure:not([hidden]) video').preload = 'metadata';
      }
    }
  }
  for (const pick of picks) pick.onclick = () => selectCase(pick);
  picker.hidden = false;
  function filter() {
    const choices = [...new FormData(filters).values()];
    for (const pick of picks) {
      const fields = JSON.parse(cardFor(pick).dataset.filters);
      pick.hidden = choices.some((choice,i) => choice && ![fields[i]].flat().includes(choice));
    }
    const matches = picks.filter(pick => !pick.hidden);
    selectCase(matches.find(pick => !cardFor(pick).hidden) || matches[0]);
    const count = matches.length;
    document.querySelector('#count').textContent = count ? count + (count === 1 ? ' case' : ' cases') : 'No matches. Clear filters to see all cases.';
  }
  for (const video of filters.closest('section').querySelectorAll('video')) {
    video.onplay = () => {
      for (const other of document.querySelectorAll('.entry video')) if (other !== video) other.pause();
    };
    video.onerror = () => {
      video.parentElement.querySelector('figcaption a').textContent = 'Playback unavailable · Open original ↗';
    };
  }
  filters.onchange = filter;
  filters.onreset = () => requestAnimationFrame(filter);
  filter();

  const slider = document.querySelector('#restitution');
  slider.oninput = () => {
    const e = Number(slider.value);
    const x = 225 + 155 * e, y = 271 - 224 * e * e;
    document.querySelector('#bounce').setAttribute('d', 'M225 271q' + (x-225) + ' ' + (2*y-542) + ' ' + (2*x-450) + ' 0');
    document.querySelector('#factor').textContent = e.toFixed(2);
    const label = document.querySelector('#height');
    label.textContent = (e * e).toFixed(2) + ' m';
    for (const node of [label,document.querySelector('#apex')]) {
      const isText = node === label;
      node.setAttribute(isText ? 'x' : 'cx', x);
      node.setAttribute(isText ? 'y' : 'cy', y - (isText ? 35 : 0));
    }
  };
}
