// Small progressive enhancements. The site works without this file: every language link already
// points at the equivalent page in the other language.
(function () {
  var KEY = "ccmacro.locale";
  var menu = document.querySelector('.menu-toggle');
  var navigation = document.getElementById('primary-nav');
  if (menu && navigation) {
    document.documentElement.classList.add('has-js');
    menu.addEventListener('click', function () {
      var open = menu.getAttribute('aria-expanded') !== 'true';
      menu.setAttribute('aria-expanded', String(open));
      navigation.classList.toggle('is-open', open);
      if (open && menu.matches(':focus-visible')) navigation.querySelector("a").focus();
    });
    document.addEventListener('keydown', function (e) {
      if (e.key === 'Escape' && menu.getAttribute('aria-expanded') === 'true') {
        menu.setAttribute('aria-expanded', 'false');
        navigation.classList.remove('is-open');
        menu.focus();
      }
    });
  }

  // 1. Language switch: keep the #fragment so the reader lands on the same section, and remember
  //    an explicit choice so "/" can send them back to it.
  var links = document.querySelectorAll("a[data-lang]");
  function carryHash() {
    links.forEach(function (a) { a.href = a.getAttribute("data-base") + location.hash; });
  }
  links.forEach(function (a) {
    a.addEventListener("click", function () {
      carryHash();
      try { localStorage.setItem(KEY, a.getAttribute("data-lang")); } catch (e) { /* storage may be blocked */ }
    });
  });
  carryHash();
  window.addEventListener("hashchange", carryHash);

  // 2. A fragment that differs only in case (#h2 for #H2) still scrolls to its section.
  function matchFragment() {
    var raw = location.hash.slice(1);
    if (!raw) return;
    var id; try { id = decodeURIComponent(raw); } catch (e) { id = raw; }
    if (document.getElementById(id)) return;
    var low = id.toLowerCase(), hit = null, all = document.querySelectorAll("[id]");
    for (var i = 0; i < all.length && !hit; i++) if (all[i].id.toLowerCase() === low) hit = all[i];
    if (hit) hit.scrollIntoView();
  }
  matchFragment();
  window.addEventListener("hashchange", matchFragment);

  // 3. A fragment that points inside a closed <details> (a claim's lineage) opens it.
  function openTarget() {
    var el = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
    for (var n = el; n; n = n.parentElement) if (n.tagName === "DETAILS") n.open = true;
  }
  openTarget();
  window.addEventListener("hashchange", openTarget);

  // 4. Print / save as PDF for the Deep Dive
  document.querySelectorAll("[data-print]").forEach(function (b) {
    b.addEventListener("click", function () { window.print(); });
  });

  // 5. Reading progress fallback & editorial chapter TOC + ScrollSpy for long-form report pages.
  var hasProgress = document.body && document.body.classList.contains("has-reading-progress");
  if (hasProgress && !(window.CSS && CSS.supports && CSS.supports("animation-timeline: scroll()"))) {
    document.documentElement.setAttribute("data-scroll-fallback", "true");
    var ticking = false;
    function updateProgress() {
      ticking = false;
      var max = document.documentElement.scrollHeight - window.innerHeight;
      var p = max > 20 ? Math.min(1, Math.max(0, window.scrollY / max)) : 0;
      document.documentElement.style.setProperty("--scroll-p", p.toFixed(4));
    }
    updateProgress();
    window.addEventListener("scroll", function () {
      if (!ticking) { ticking = true; window.requestAnimationFrame(updateProgress); }
    }, { passive: true });
    window.addEventListener("resize", updateProgress, { passive: true });
  }

  // Auto-populate report TOC & ScrollSpy where [data-report-toc] and <article class="memo"> exist.
  var tocBox = document.querySelector("[data-report-toc]");
  var article = document.querySelector("article.memo, article.research-article");
  if (tocBox && article) {
    var headings = Array.prototype.slice.call(article.querySelectorAll("h2"));
    var tocList = tocBox.querySelector("ol, ul");
    if (tocList && headings.length >= 2) {
      var tocLinks = [];
      var numbered = article.matches(".memo") && headings.some(function (h) {
        return /^\d+[.、]\s*/.test(h.textContent.trim());
      });
      headings.forEach(function (h, idx) {
        if (!h.id) h.id = "sec-" + String(idx + 1).padStart(2, "0");
        var num = String(idx + 1).padStart(2, "0");
        if (!numbered) h.setAttribute("data-sec-num", num);
        var li = document.createElement("li");
        var a = document.createElement("a");
        a.href = "#" + h.id;
        a.className = "toc-link";
        var numEl = document.createElement("span");
        numEl.className = "toc-num";
        numEl.textContent = num;
        var txtEl = document.createElement("span");
        txtEl.textContent = h.textContent.trim();
        if (!numbered) a.appendChild(numEl);
        a.appendChild(txtEl);
        li.appendChild(a);
        tocList.appendChild(li);
        tocLinks.push({ id: h.id, el: h, link: a });
      });
      tocBox.removeAttribute("hidden");
      var disclosure = tocBox.querySelector("details");
      if (disclosure) disclosure.open = window.matchMedia("(min-width: 1001px)").matches;
      function spyToc() {
        var limit = window.innerHeight * 0.34;
        var active = tocLinks[0];
        for (var i = 0; i < tocLinks.length; i++) {
          if (tocLinks[i].el.getBoundingClientRect().top <= limit) active = tocLinks[i];
        }
        tocLinks.forEach(function (item) {
          var on = item === active;
          item.link.classList.toggle("is-active", on);
          if (on) item.link.setAttribute("aria-current", "location");
          else item.link.removeAttribute("aria-current");
        });
      }
      spyToc();
      window.addEventListener("scroll", spyToc, { passive: true });
    }
  }
})();

(function () {
  const toggle = document.getElementById("series-toggle");
  if (!toggle) return;
  const input = toggle.querySelector("input");
  function filterSeries() {
    document.querySelectorAll(".series-book [data-extra]").forEach(row => row.hidden = !input.checked);
  }
  toggle.hidden = false;
  input.addEventListener("change", filterSeries);
  filterSeries();
})();
