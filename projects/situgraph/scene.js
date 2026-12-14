const slider = document.querySelector('#angle');
const items = Array.from(document.querySelectorAll('.item'));
const observer = [3.2, 1.8];

function lookAround() {
  const heading = Number(slider.value);
  document.querySelector('#degrees').textContent = heading + '°';
  document.querySelector('#direction').setAttribute('transform', 'rotate(' + -heading + ')');
  const front = items.filter(item => {
    const [x, y] = item.dataset.xy.split(',').map(Number);
    const bearing = Math.atan2(y - observer[1], x - observer[0]) * 180 / Math.PI;
    const relative = (bearing - heading + 540) % 360 - 180;
    const visible = Math.abs(relative) <= 22.5;
    item.classList.toggle('front', visible);
    return visible;
  });
  const names = front.map(item => item.textContent.trim().toLowerCase());
  document.querySelector('#answer').textContent = 'In front of you — ' + (names.join(', ') || 'no objects');
}

document.querySelector('#angleControls').hidden = false;
slider.addEventListener('input', lookAround);
lookAround();
