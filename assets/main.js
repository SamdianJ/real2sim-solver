/* All controls work from a checkout and under a GitHub Pages project prefix. */
(() => {
  'use strict';
  const one = selector => document.querySelector(selector);
  const list = selector => [...document.querySelectorAll(selector)];

  function pick(control, key, panel, value) {
    list(control).forEach(el => el.setAttribute('aria-pressed', String(el.dataset[key] === value)));
    list(panel).forEach(el => { el.hidden = el.getAttribute(panel.slice(1,-1)) !== value; });
  }
  list('[data-pose]').forEach(b => b.addEventListener('click', () => {
    pick('[data-pose]', 'pose', '[data-frame]', b.dataset.pose);
    one('#pose-time').textContent = b.dataset.time + ' s';
    one('.stamp span').textContent = b.dataset.id;
    one('.stamp b').textContent = b.dataset.note;
  }));

  list('[data-chapter]').forEach(b => b.addEventListener('click', () => {
    pick('[data-chapter]', 'chapter', '[data-example]', b.dataset.chapter);
  }));
  list('[data-config]').forEach(b => b.addEventListener('click', () => {
    pick('[data-config]', 'config', '[data-result]', b.dataset.config);
  }));
  list('[data-clip]').forEach(b => b.addEventListener('click', () => {
    if (b.getAttribute('aria-pressed') === 'true') return;
    list('[data-movie]').forEach(v => v.pause());
    pick('[data-clip]', 'clip', '[data-movie]', b.dataset.clip);
    pick('[data-clip]', 'clip', '[data-note-clip]', b.dataset.clip);
  }));
  list('video').forEach(video => {
    video.addEventListener('play', () => {
      list('video').forEach(other => { if (other !== video && !other.paused) other.pause(); });
    });
    video.addEventListener('error', () => {
      if (video.parentElement.querySelector('.movie-error')) return;
      const msg = document.createElement('a');
      msg.className = 'movie-error';
      msg.href = video.getAttribute('src');
      msg.textContent = '当前浏览器无法播放，打开 MP4 文件 ↗';
      video.insertAdjacentElement('afterend', msg);
    });
  });

  function seek(video, seconds, play = false) {
    video.dataset.seekTo = seconds;
    const apply = () => {
      video.currentTime = Number(video.dataset.seekTo);
      if (play) video.play().catch(() => {});
    };
    if (video.readyState >= 1) {
      apply();
    } else if (!video.dataset.waiting) {
      video.dataset.waiting = 'true';
      video.addEventListener('loadedmetadata', () => {
        delete video.dataset.waiting;
        apply();
      }, {once:true});
      video.load();
    }
  }
  list('[data-jump]').forEach(b => b.addEventListener('click', () => {
    seek(one('[data-movie="success"]'), Number(b.dataset.jump), true);
  }));

  // The comparison film holds the 40° pose, so index by the archived clock.
  const readings = JSON.parse(one('#angle-clock').textContent);
  const film = one('#joint-film');
  const slider = one('#angle');
  const degrees = x => x.toFixed(1) + '°';
  const short = row => (row[0]+row[2])/2;
  function showReading(index, updateRange) {
    const row = readings[Math.max(0,Math.min(index,readings.length - 1))];
    const midpoint = short(row);
    one('#angle-value').textContent = degrees(midpoint);
    if (updateRange) slider.value = midpoint;
    for (const [key,value] of [['old',row[1]],['new',row[3]]]) {
      one('#'+key+'-angle').textContent = degrees(value);
      one('#'+key+'-needle').setAttribute('transform', 'rotate(' + -value + ' 14 84)');
    }
    slider.setAttribute('aria-valuetext', '短端约 ' + degrees(midpoint) + '，四板长边 ' +
      degrees(row[1]) + '，斜折长边 ' + degrees(row[3]));
  }
  function matchAngle() {
    film.pause();
    const target = Number(slider.value);
    let closest = 0;
    readings.forEach((row,i) => {
      if (Math.abs(short(row)-target) < Math.abs(short(readings[closest])-target)) closest = i;
    });
    showReading(closest,false);
    seek(film,(closest + 0.25)/25);
  }
  slider.addEventListener('input',matchAngle);
  one('#match').addEventListener('click', () => {slider.value = 40; matchAngle();});
  function sync() {
    if (!film.seeking && !film.dataset.waiting) showReading(Math.floor(film.currentTime * 25 + 1e-5),true);
  }
  ['timeupdate','seeked','play','ended'].forEach(type => film.addEventListener(type,sync));
  if (film.requestVideoFrameCallback) {
    const syncFrame = (_, metadata) => {
      if (!film.paused && !film.seeking) showReading(Math.round(metadata.mediaTime*25),true);
      film.requestVideoFrameCallback(syncFrame);
    };
    film.requestVideoFrameCallback(syncFrame);
  }
  showReading(75,true);
})();
