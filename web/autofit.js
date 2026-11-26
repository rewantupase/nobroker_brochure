/* Auto-fit: every [data-fit] box keeps its size and position; its text shrinks (down to data-min px)
   until it fits. With data-trim="<selector>", list items are dropped from the end and a "+N more" line
   is added when shrinking alone is not enough. Boxes that still overflow get class "fit-fail". */
(function () {
  window.__fitDone = false;
  function fits(el) {
    var w = el.scrollWidth <= el.clientWidth + 1;
    if (el.classList.contains('one')) return w;   /* single line: width only */
    return w && el.scrollHeight <= el.clientHeight + 1;
  }
  function fit(el) {
    el.style.fontSize = '';
    var min = parseFloat(el.dataset.min || 9), fs = parseFloat(getComputedStyle(el).fontSize);
    while (!fits(el) && fs > min) { fs -= 0.5; el.style.fontSize = fs + 'px'; }
    if (!fits(el) && el.dataset.trim) {
      var items = Array.prototype.slice.call(el.querySelectorAll(el.dataset.trim)), hidden = 0, more = null;
      while (!fits(el) && items.length > 1) {
        items.pop().remove(); hidden++;
        if (!more) { more = document.createElement(items[0].tagName); more.className = (items[0].className || '') + ' more'; }
        more.textContent = '+' + hidden + ' more'; items[items.length - 1].parentNode.appendChild(more);
      }
    }
    el.classList.toggle('fit-fail', !fits(el));
  }
  function run() { document.querySelectorAll('[data-fit]').forEach(fit); window.__fitDone = true; }
  window.refit = run;
  function start() { (document.fonts && document.fonts.ready ? document.fonts.ready : Promise.resolve()).then(run); }
  if (document.readyState === 'complete') start(); else window.addEventListener('load', start);
})();
