// Only loaded in the public demo. Shows a banner, hides Configure, and keeps the "interviews left" count fresh.
(function () {
  var bar = document.createElement("div");
  bar.style.cssText = "background:#1f2937;color:#fff;font-size:13px;padding:8px 12px;text-align:center;line-height:1.4";
  document.body.insertBefore(bar, document.body.firstChild);
  document.querySelectorAll('a[href="/config"]').forEach(function (a) { a.remove(); });
  function refresh() {
    fetch("/api/demo").then(function (r) { return r.json(); }).then(function (d) {
      if (!d.enabled) return;
      var left = d.has_profile ? d.left + " of " + d.max + " free interviews left. " : d.max + " free interviews. ";
      bar.innerHTML = "<b>Public demo</b> (free open-source model, so grading is less reliable). " + left +
        'Want unlimited? <a style="color:#93c5fd" target="_blank" rel="noopener" href="' + d.repo + '">Get the code and use your own key</a>.';
    }).catch(function () {});
  }
  refresh(); setInterval(refresh, 8000);
})();
