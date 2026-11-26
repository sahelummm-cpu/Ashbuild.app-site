// Gem Rings — nav shadow, scroll reveals, sparkles, and interactive ring spin in the hero.
(function () {
  var nav = document.getElementById("nav");
  function onScroll() { if (nav) nav.classList.toggle("scrolled", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Scroll fade-in reveals
  var items = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        e.target.classList.add("in");
        io.unobserve(e.target);
      });
    }, { threshold: 0.12 });
    items.forEach(function (el) { io.observe(el); });
  } else {
    items.forEach(function (el) { el.classList.add("in"); });
  }

  // Drifting sparkles
  document.querySelectorAll(".sparkles").forEach(function (layer) {
    var n = parseInt(layer.dataset.count || "16", 10);
    for (var i = 0; i < n; i++) {
      var s = document.createElement("i");
      var size = 8 + Math.random() * 14;
      s.style.left = Math.random() * 100 + "%";
      s.style.top = Math.random() * 100 + "%";
      s.style.width = s.style.height = size + "px";
      s.style.animationDelay = (-Math.random() * 3.6).toFixed(2) + "s";
      s.style.animationDuration = (2.6 + Math.random() * 2.4).toFixed(2) + "s";
      layer.appendChild(s);
    }
  });

  // Hero Momo + Rings: click/tap to give it a satisfying spin + pop bounce
  var heroBtn = document.getElementById("heroSpin");
  if (heroBtn) {
    var body = heroBtn.querySelector(".body");
    var hint = document.getElementById("spinHint");
    var angle = 0;
    var messages = ["Great!", "Excellent!", "Amazing!", "Fantastic!"];
    var count = 0;
    heroBtn.addEventListener("click", function () {
      angle += 360;
      if (body) {
        body.style.animation = "none";
        body.style.transform = "rotate(" + angle + "deg) scale(1.07)";
        setTimeout(function () { body.style.transform = "rotate(" + angle + "deg) scale(1)"; }, 220);
      }
      if (navigator.vibrate) navigator.vibrate(14);
      if (hint) {
        hint.textContent = messages[count % messages.length];
        count++;
      }
    });
  }

  var year = document.getElementById("year");
  if (year) year.textContent = new Date().getFullYear();
})();
