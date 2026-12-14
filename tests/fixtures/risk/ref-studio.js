// Fixture: original first-party script for the reference.
(function () {
  var plates = document.querySelectorAll('[data-kv-drift]');
  function kvDrift() {
    var y = window.scrollY || 0;
    for (var i = 0; i < plates.length; i++) {
      var speed = parseFloat(plates[i].getAttribute('data-kv-drift')) || 0.2;
      plates[i].style.translate = '0 ' + (y * speed * -1).toFixed(1) + 'px';
    }
    window.requestAnimationFrame(kvDrift);
  }
  window.requestAnimationFrame(kvDrift);
  var tiles = document.querySelectorAll('.kv-tile');
  var io = new IntersectionObserver(function (entries) {
    entries.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add('kv-in'); io.unobserve(e.target); } });
  }, { rootMargin: '0px 0px -12% 0px', threshold: 0.18 });
  tiles.forEach(function (t) { io.observe(t); });
})();
