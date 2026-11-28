(function () {
  var nav = document.getElementById('nav');
  if (nav) {
    var onScroll = function () {
      if (window.scrollY > 10) nav.classList.add('scrolled');
      else nav.classList.remove('scrolled');
    };
    window.addEventListener('scroll', onScroll, { passive: true });
    onScroll();
  }
  var yr = document.getElementById('year');
  if (yr) yr.textContent = String(Math.max(2026, new Date().getFullYear()));
})();
