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

const filters = document.querySelector('#filters');
if (filters) {
  const cards = [...document.querySelectorAll('[data-filters]')];
  function filter() {
    const choices = [...new FormData(filters).values()];
    for (const card of cards) {
      const fields = JSON.parse(card.dataset.filters);
      card.hidden = choices.some((choice,i) => choice && ![fields[i]].flat().includes(choice));
    }
    const count = cards.filter(card => !card.hidden).length;
    document.querySelector('#count').textContent = count ? count + (count === 1 ? ' case' : ' cases') : 'No matches. Clear filters to see all cases.';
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
