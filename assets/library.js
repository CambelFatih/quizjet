// Library (scripts/build_library.py), the miniapp's Library on the web (quizjet-bot wwwroot/miniapp/kutuphane.html,
// oyna.html). Two pages use it:
// - /library/: two tabs (owner decision 2026-11-16): Trivia (Open Trivia DB's shelves) and Curious Questions (MKQA's
//   topics); the URL hash opens one shelf or topic (#history, #mkqa-songs) with its filters, #curious opens the second
//   tab, the last tab is remembered on the device. The quiz language picker (when packs exist in several languages)
//   keeps one language on screen; a tab with no packs in it is left out and the tab bar with it.
// - a pack page: the player. 30 s per question; a timed-out question passes unanswered; after a pick the right answer
//   shows and the next question follows by itself (1.2 s when right, 2.2 s when wrong); Previous reviews earlier
//   questions, Next skips (unanswered) or moves on; the result lists every question. Nothing is sent or stored.
//   Nothing moves when a question is answered (owner, 2026-11-16: the options jumped up as the timer vanished): the
//   timer stays in place, stopped and dimmed at the time that was left, and the verdict has a reserved line.
//   A video question (QuizJet Studio, owner 2026-11-29) plays its question clip with the question and, once answered,
//   its solution clip, then waits on its last frame for Next (owner 2026-12-03: "direk sonraki soruya geçmesin, tuşa
//   basıldığında manuel ilerlensin"); ↺ plays it again. A review shows the solution, not playing.
// Text goes in with textContent only: one source answer is literally "<marquee></marquee>".
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var each = function (list, fn) { [].forEach.call(list, fn); };
  function fill(t, a, b) { return t.replace("{0}", a).replace("{1}", b); }

  function shelves() {
    var grid = $("lb-shelves"), pick = $("lb-lang"), sections = document.querySelectorAll(".lb-shelf"), filters = {};
    var bar = $("lb-tabs"), credits = document.querySelectorAll(".lb-shelf .quiz-note[data-lang]"), tab = "trivia";
    try { if (localStorage.getItem("lb-tab") === "curious") tab = "curious"; } catch (x) {}
    // The filters outlive a visit to a pack and back (the miniapp keeps them for the session too).
    try { filters = JSON.parse(sessionStorage.getItem("lb-filters") || "{}") || {}; } catch (x) {}
    if (pick) {
      try { var saved = localStorage.getItem("lb-lang"); if (saved && pick.querySelector('option[value="' + saved + '"]')) pick.value = saved; } catch (x) {}
      pick.addEventListener("change", function () {
        try { localStorage.setItem("lb-lang", pick.value); } catch (x) {}
        apply();
      });
      $("lb-langs").hidden = false;
    }
    function apply() {
      var open = decodeURIComponent(location.hash.slice(1)), found = false, per = { trivia: 0, curious: 0 };
      if (open === "curious" || open === "trivia") tab = open;
      each(sections, function (s) { if (s.id === open) tab = s.getAttribute("data-tab") || tab; });
      each(sections, function (s) {
        var f = filters[s.id] || (filters[s.id] = { level: "", topic: "" }), n = 0, shown = 0;
        // A filter value of another quiz language is hidden (and dropped if it was chosen); a row left with one value goes.
        each(s.querySelectorAll("[data-f]"), function (row) {
          var name = row.getAttribute("data-f"), left = 0;
          each(row.children, function (b) {
            var l = b.getAttribute("data-l");
            b.hidden = !!(l !== null && pick && (" " + l + " ").indexOf(" " + pick.value + " ") < 0);
            if (b.hidden && b.getAttribute("data-v") === f[name]) f[name] = "";
            left += l !== null && !b.hidden;
          });
          each(row.children, function (b) { b.setAttribute("aria-pressed", String(b.getAttribute("data-v") === f[name])); });
          row.hidden = left < 2;
        });
        each(s.querySelectorAll(".quiz-list li"), function (li) {
          var mine = !pick || li.getAttribute("data-lang") === pick.value;
          var hit = mine && (!f.level || li.getAttribute("data-level") === f.level) && (!f.topic || li.getAttribute("data-topic") === f.topic);
          n += mine;
          shown += hit;
          li.hidden = !hit;
        });
        s.querySelector(".discover-empty").hidden = shown > 0;
        s.querySelector(".lb-up").hidden = false;
        var card = grid.querySelector('[data-shelf="' + s.id + '"]');
        card.querySelector("small span").textContent = n;
        card.hidden = !n;
        per[s.getAttribute("data-tab") || "trivia"] += n;
        s.hidden = s.id !== open;
        found = found || s.id === open;
      });
      if (!per[tab]) tab = per.trivia ? "trivia" : "curious";
      if (bar) {
        bar.hidden = !(per.trivia && per.curious);
        each(bar.children, function (b) {
          var t = b.getAttribute("data-tab");
          b.setAttribute("aria-selected", String(t === tab));
          b.querySelector("small").textContent = per[t];
        });
      }
      each(grid.children, function (li) { if (li.getAttribute("data-tab") !== tab) li.hidden = true; });
      // Each shelf credits its own sources (the books shelf: "© QuizJet"); only the chosen quiz language's line shows.
      each(credits, function (p) { p.hidden = !!pick && p.getAttribute("data-lang") !== pick.value; });
      try { localStorage.setItem("lb-tab", tab); } catch (x) {}
      grid.hidden = found;
      if (bar && found) bar.hidden = true;
    }
    if (bar) each(bar.children, function (b) {
      b.addEventListener("click", function () {
        tab = b.getAttribute("data-tab");
        if (location.hash.slice(1) === "curious" || location.hash.slice(1) === "trivia") history.replaceState(null, "", "#" + tab);
        apply();
      });
    });
    each(sections, function (s) {
      var f = filters[s.id] || (filters[s.id] = { level: "", topic: "" });
      ["level", "topic"].forEach(function (n) { if (!s.querySelector('[data-f="' + n + '"]')) f[n] = ""; });
      each(s.querySelectorAll("[data-f]"), function (row) {
        var name = row.getAttribute("data-f");
        if (![].some.call(row.children, function (b) { return b.getAttribute("data-v") === f[name]; })) f[name] = "";
        each(row.children, function (b) {
          b.setAttribute("aria-pressed", String(b.getAttribute("data-v") === f[name]));
          b.addEventListener("click", function () {
            f[name] = b.getAttribute("data-v");
            each(row.children, function (x) { x.setAttribute("aria-pressed", String(x === b)); });
            try { sessionStorage.setItem("lb-filters", JSON.stringify(filters)); } catch (x) {}
            apply();
          });
        });
      });
    });
    window.addEventListener("hashchange", function () { apply(); window.scrollTo(0, 0); });
    apply();
  }

  function player() {
    var D = JSON.parse($("lb-data").textContent), qs = D.questions, c = D.copy, LIMIT = D.seconds * 1000;
    var home = $("lb-home"), play = $("lb-player"), done = $("lb-done"), opts = $("lb-o"), fb = $("lb-fb");
    var prev = $("lb-prev"), next = $("lb-next"), vid = $("lb-v"), stepBtn = $("lb-step"), sb = $("lb-sb"), sm = $("lb-sm"), rp = $("lb-rp");
    // The next clip loads ahead in a hidden twin and the two swap when it is due: a tap starts it at once instead of
    // leaving the last frame frozen while the network answers (owner 2026-12-02: "tuşa basınca bir süre hiçbir şey olmuyor").
    var spare = vid.cloneNode();
    spare.removeAttribute("id");
    spare.preload = vid.preload = "auto";   // the page's own video says "none": nothing loads before it has a src
    vid.parentNode.insertBefore(spare, vid.nextSibling);
    var log, askedAt, view, timer, auto, started;   // log[i] = {s: picked option or null, to: timed out, sk: skipped, left: ms}
    var steps = null, k = 0, raf = 0;                // step-by-step mode: pause points of the playing solution clip

    function stop() {
      clearInterval(timer); clearTimeout(auto); timer = auto = vid.onended = spare.onended = null; vid.pause();
      cancelAnimationFrame(raf); raf = 0; steps = null; stepBtn.hidden = sb.hidden = sm.hidden = rp.hidden = true;
    }
    // Step by step (owner 2026-12-02: "öğrenmeye daha çok yarayan seçeneği seçiyorum"): the solution clip pauses at each
    // step (QuizJet Studio's marks, seconds into the clip: video.steps); "Continue" or a tap on the video goes on. It can be
    // switched off; the choice stays on the device. A clip without steps plays through as before.
    function stepsOn() { try { return localStorage.getItem("lb-steps") !== "0"; } catch (x) { return true; } }
    function watch() {
      raf = 0;
      if (!steps || k >= steps.length || !stepsOn()) return;
      if (!vid.paused && vid.currentTime >= steps[k] - 0.05) {
        vid.pause();
        label();
        stepBtn.hidden = sb.hidden = false;
        return;
      }
      raf = requestAnimationFrame(watch);
    }
    function label() { stepBtn.textContent = c.lbStepNext + " ▶ " + (k + 1) + "/" + (steps.length + 1); }
    function resume() {
      if (stepBtn.hidden) return;
      stepBtn.hidden = sb.hidden = true;
      k++;
      vid.play().catch(function () {});
      if (!raf) raf = requestAnimationFrame(watch);
    }
    // ◀ goes back one step and waits there; from the first step it plays the first one again.
    function stepBack() {
      if (stepBtn.hidden) return;
      if (k) { k--; vid.currentTime = Math.max(0, steps[k] - 0.05); return label(); }
      stepBtn.hidden = sb.hidden = true;
      vid.currentTime = 0;
      vid.play().catch(function () {});
      if (!raf) raf = requestAnimationFrame(watch);
    }
    function stepwise(list) {
      steps = list && list.length ? list : null;
      k = 0;
      sm.hidden = !steps;
      sm.setAttribute("aria-pressed", String(stepsOn()));
      if (steps && !raf) raf = requestAnimationFrame(watch);
    }
    [vid, spare].forEach(function (v) {
      v.addEventListener("play", function () { if (v === vid) rp.hidden = true; });
      v.addEventListener("ended", function () { if (v === vid && stepBtn.hidden) rp.hidden = false; });
      v.addEventListener("click", resume);
    });
    rp.addEventListener("click", function () {
      vid.currentTime = 0;
      if (vid.src === (qs[view].v || {}).solution) stepwise(qs[view].v.steps);
      vid.play().catch(function () {});
    });
    stepBtn.addEventListener("click", resume);
    sb.addEventListener("click", stepBack);
    sm.addEventListener("click", function () {
      var on = !stepsOn();
      try { localStorage.setItem("lb-steps", on ? "1" : "0"); } catch (x) {}
      sm.setAttribute("aria-pressed", String(on));
      if (!on) resume(); else if (steps && !raf) raf = requestAnimationFrame(watch);
    });
    // The question clip while it is live, the solution once answered; the box keeps its size, nothing moves.
    function warm(q, live) {
      var url = q && q.v && (live ? q.v.question : q.v.solution);
      if (url && spare.getAttribute("src") !== url) spare.src = url;
    }
    function film(q, live) {
      if (!q.v) { vid.hidden = true; return vid.removeAttribute("src"); }
      var url = live ? q.v.question : q.v.solution;
      if (spare.getAttribute("src") === url) { var was = vid; vid = spare; spare = was; was.pause(); was.hidden = true; }
      else vid.src = url;
      vid.hidden = false;
      vid.currentTime = 0;
      // The poster is the question clip's last frame: right behind the solution, wrong before the question starts.
      if (live) vid.removeAttribute("poster"); else vid.poster = q.v.poster;
      // No browser controls (owner 2026-12-02: the big play sign over a paused clip was "aşırı rahatsız"): the clip
      // plays by itself and rests on its last frame; our small ↺ replays it (an answered question's solution too).
      vid.controls = false;
      rp.hidden = live;
      if (live) { vid.play().catch(function () { rp.hidden = false; }); warm(q, false); }
    }
    function verdict(i) {
      var r = log[i], right = r.s === qs[i].a, missed = r.sk || r.to;
      fb.textContent = "";
      if (!missed) {
        var mark = document.createElement("span");
        mark.className = "lb-fi";
        mark.setAttribute("aria-hidden", "true");
        mark.textContent = right ? "✓" : "✕";
        fb.appendChild(mark);
      }
      fb.appendChild(document.createTextNode(r.sk ? c.lbSkipped : r.to ? c.lbTimedOut : right ? c.lbCorrect : c.lbWrong));
      fb.className = "lb-feedback " + (missed ? "lb-missed" : right ? "lb-right" : "lb-wrong");
    }
    // Question i: live (not answered yet, its clock runs from the first time it was shown) or answered (marked).
    function draw(i, reviewing) {
      stop();
      view = i;
      var q = qs[i], live = i === log.length;
      $("lb-pos").textContent = fill(c.lbQuestionOf, i + 1, qs.length);
      $("lb-rv").hidden = !reviewing;
      $("lb-q").textContent = q.q;
      film(q, live);
      opts.textContent = "";
      q.o.forEach(function (text, k) {
        var b = document.createElement("button"), letter = document.createElement("span"), label = document.createElement("span");
        b.type = "button";
        letter.className = "lb-k";
        letter.textContent = String.fromCharCode(65 + k);  // A, B, C… as in the miniapp
        label.textContent = text;
        b.appendChild(letter);
        b.appendChild(label);
        if (live) b.addEventListener("click", function () { answer(k, ""); });
        else {
          b.disabled = true;
          var state = k === q.a ? "lb-right" : k === log[i].s ? "lb-wrong" : "";
          if (state) {
            var mark = document.createElement("span");
            mark.className = "lb-mark";
            mark.setAttribute("aria-hidden", "true");
            mark.textContent = state === "lb-right" ? "✓" : "✕";
            b.appendChild(mark);
            b.className = state;
          }
        }
        opts.appendChild(b);
      });
      opts.className = "lb-options" + (live ? "" : " lb-done");
      // The timer keeps its place: an answered question shows it stopped where it was, dimmed.
      $("lb-tm").className = "lb-timer" + (live ? "" : " lb-off");
      $("lb-tmt").textContent = "";
      if (!live) $("lb-tmb").style.width = ((log[i].left || 0) / LIMIT * 100).toFixed(1) + "%";
      if (live) { fb.textContent = ""; fb.className = "lb-feedback"; } else verdict(i);
      prev.disabled = i === 0;
      next.textContent = (!live && i === qs.length - 1 ? c.lbFinish : c.lbNext) + " ›";
      if (live) {
        if (askedAt[i] === undefined) askedAt[i] = Date.now();
        tick();
        timer = setInterval(tick, 250);
      }
    }
    function tick() {
      var left = LIMIT - (Date.now() - askedAt[view]);
      if (left <= 0) return answer(null, "to");
      $("lb-tmb").style.width = (left / LIMIT * 100).toFixed(1) + "%";
      $("lb-tmt").textContent = fill(c.lbTimeLeft, Math.ceil(left / 1000));
    }
    function answer(k, how) {
      log.push({ s: k, to: how === "to", sk: how === "sk", left: Math.max(0, LIMIT - (Date.now() - askedAt[view])) });
      draw(view, false);
      if (qs[view].v && how !== "sk") {
        vid.controls = false;
        vid.play().catch(function () {});
        stepwise(qs[view].v.steps);
        warm(qs[view + 1], true);
      } else auto = setTimeout(forward, k === qs[view].a ? 1200 : 2200);
    }
    // Next: skip a live question; from an answered one, the next answered one (reviewing), the live one, or the result.
    function forward() {
      if (view === log.length) return answer(null, "sk");
      if (view + 1 < log.length) return draw(view + 1, true);
      if (log.length < qs.length) { draw(log.length, false); return $("lb-q").focus(); }
      result();
    }
    function result() {
      stop();
      var right = 0, rows = $("lb-rows");
      rows.textContent = "";
      log.forEach(function (r, i) {
        var ok = r.s === qs[i].a, li = document.createElement("li");
        right += ok;
        li.textContent = (ok ? "✅ " : r.sk ? "⏭ " : r.to ? "⏱ " : "❌ ") + qs[i].q;
        rows.appendChild(li);
      });
      play.hidden = true;
      done.hidden = false;
      $("lb-score").textContent = fill(c.lbScore, right, qs.length);
      $("lb-time").textContent = fill(c.lbResultTime, Math.round((Date.now() - started) / 1000));
      $("lb-retry").focus();
    }
    function start() {
      log = [];
      askedAt = [];
      started = Date.now();
      home.hidden = done.hidden = true;
      play.hidden = false;
      draw(0, false);
      $("lb-q").focus();
    }
    prev.addEventListener("click", function () { if (view > 0) draw(view - 1, true); });
    next.addEventListener("click", forward);
    $("lb-start").addEventListener("click", start);
    $("lb-retry").addEventListener("click", start);
    $("lb-back").addEventListener("click", function () {
      done.hidden = true;
      home.hidden = false;
      $("lb-start").focus();
    });
    warm(qs[0], true);
    $("lb-static").hidden = true;
    $("lb-start").hidden = false;
  }

  if ($("lb-shelves")) shelves();
  if ($("lb-data")) player();
})();
