const theme = document.querySelector('.theme');
theme.addEventListener('click', () => {
  const light = document.documentElement.classList.toggle('light');
  theme.title = light ? 'Switch to dark theme' : 'Switch to light theme';
  theme.setAttribute('aria-label', theme.title);
});

// Keep a finding in the same position in the plot and the table.
const plot = document.querySelector('.pairs');
const body = document.querySelector('tbody');
const pairs = new Map([...plot.children].map(item => [item.dataset.id, item]));
const rows = [...body.rows];
rows.forEach(row => {
  const pair = pairs.get(row.dataset.id);
  const highlight = () => {
    const active = row.matches(':hover') || pair.matches(':hover,:focus-visible');
    row.classList.toggle('active', active);
    pair.classList.toggle('active', active);
  };
  for (const item of [row, pair]) {
    for (const event of ['pointerenter', 'pointerleave', 'focus', 'blur']) {
      item.addEventListener(event, highlight);
    }
  }
});

document.querySelectorAll('thead button').forEach((button, index) => {
  button.addEventListener('click', () => {
    const th = button.closest('th');
    const ascending = th.getAttribute('aria-sort') === 'descending';
    document.querySelector('th[aria-sort]')?.removeAttribute('aria-sort');
    th.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');
    const value = row => Number(index ? row.cells[index].dataset.value : row.dataset.id);
    rows.sort((a, b) => (ascending ? 1 : -1) * (value(a) - value(b)) || a.dataset.id - b.dataset.id);
    for (const row of rows) {
      plot.append(pairs.get(row.dataset.id));
      body.append(row);
    }
  });
});

const details = document.querySelectorAll('details');
window.addEventListener('beforeprint', () => details.forEach(item => {
  item.dataset.wasOpen = item.open;
  item.open = true;
}));
window.addEventListener('afterprint', () => details.forEach(item => {
  item.open = item.dataset.wasOpen === 'true';
}));
