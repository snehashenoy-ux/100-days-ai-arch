/* Massing Tetris · Day 12 of 100 Days of AI × Architecture
   p5.js 1.11 in instance mode, so it never clashes with other scripts on the site.
   The rules (site, envelope, programme, score) live in rules.js as MT. */
(() => {
  const { COLS, ROWS, PIECES, PROGRAMMES, SHAPES } = MT;
  const PAPER = "#0A1626", INK = "#CFE6FF", DIM = "#8FB4DB", GRID = "#142B47", ENV = "#11263F", RED = "#FF5A5A";
  const $ = (id) => document.getElementById(id);
  const now = () => performance.now();

  // ---------- state ----------
  let grid, bag, cur, next, used, violations, logItems, lastClean;
  let state = "start";                 // start | play | paused | over
  let dropAt = 0, flashT = -1e9, shakeT = -1e9;
  let cell = 30, left = 36, bottom = 26;
  let P;                               // the p5 instance

  function reset() {
    grid = Array.from({ length: ROWS }, () => Array(COLS).fill(null));
    bag = []; cur = null; used = 0; violations = 0; logItems = []; lastClean = 0;
    next = pull();
  }

  // ---------- sound (tiny WebAudio blips, no p5.sound) ----------
  let ac = null, muted = false;
  function beep(freq, dur = 0.08, type = "sine", vol = 0.15, slide = 0) {
    if (muted) return;
    try {
      ac = ac || new (window.AudioContext || window.webkitAudioContext)();
      if (ac.state === "suspended") ac.resume();
      const t = ac.currentTime, o = ac.createOscillator(), g = ac.createGain();
      o.type = type;
      o.frequency.setValueAtTime(freq, t);
      if (slide) o.frequency.exponentialRampToValueAtTime(slide, t + dur);
      g.gain.setValueAtTime(vol, t);
      g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(g); g.connect(ac.destination);
      o.start(t); o.stop(t + dur + 0.02);
    } catch { /* no audio, no problem */ }
  }

  // ---------- pieces ----------
  function pull() {
    if (!bag.length) {
      bag = Object.keys(SHAPES);
      for (let i = bag.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [bag[i], bag[j]] = [bag[j], bag[i]];
      }
    }
    return bag.pop();
  }
  function make(key) {
    const s = SHAPES[key], m = s.m.map((row) => row.slice());
    return { key, prog: s.prog, m, c: Math.floor((COLS - m[0].length) / 2), r: 0 };
  }
  function cellsOf(pc, dc = 0, dr = 0, m = pc.m) {
    const out = [];
    m.forEach((row, i) => row.forEach((v, j) => { if (v) out.push({ c: pc.c + j + dc, r: pc.r + i + dr }); }));
    return out;
  }
  const hits = (cells) => cells.some(({ c, r }) => c < 0 || c >= COLS || r >= ROWS || (r >= 0 && grid[r][c]));
  const rot = (m) => Array.from({ length: m[0].length }, (_, i) => Array.from({ length: m.length }, (_, j) => m[m.length - 1 - j][i]));
  const interval = () => Math.max(220, 650 - used * 12);

  // ---------- moves ----------
  function move(dc, dr) {
    if (!cur || state !== "play" || hits(cellsOf(cur, dc, dr))) return false;
    cur.c += dc; cur.r += dr;
    return true;
  }
  function rotate() {
    if (!cur || state !== "play") return;
    const m = rot(cur.m);
    for (const kick of [0, -1, 1, -2, 2]) {          // simple wall kicks
      if (!hits(cellsOf(cur, kick, 0, m))) { cur.m = m; cur.c += kick; beep(520, 0.03, "triangle", 0.05); return; }
    }
  }
  function softDrop() {
    if (state !== "play") return;
    if (!move(0, 1)) lock();
    dropAt = now() + interval();
  }
  function hardDrop() {
    if (state !== "play") return;
    while (move(0, 1));
    lock();
  }
  function skip() {
    if (!cur || state !== "play") return;
    addLog(`#${used + 1} ${PROGRAMMES[cur.prog].label} sent to the skip`, "skip");
    used++;
    beep(220, 0.14, "sawtooth", 0.05, 90);
    spawn();
  }
  function ghostDrop() {
    let d = 0;
    while (!hits(cellsOf(cur, 0, d + 1))) d++;
    return d;
  }

  function lock() {
    const cells = cellsOf(cur);
    const issues = MT.checkPiece(cur.prog, cells);
    const progBad = issues.includes("ground") || issues.includes("upper");
    for (const { c, r } of cells) grid[r][c] = { prog: cur.prog, bad: progBad || !MT.inEnvelope(c, r) };
    used++;
    if (issues.length) {
      violations += issues.length;
      for (const i of issues) addLog(`#${used} ${PROGRAMMES[cur.prog].label} ${MT.MESSAGES[i]} −${MT.PENALTY.toFixed(2)}`, "bad", i);
      flashT = shakeT = now();
      beep(90, 0.25, "square", 0.07, 55);
    } else {
      beep(150, 0.07, "sine", 0.18, 70);
    }
    const s = MT.score(grid, violations);
    if (s.clean > lastClean) {
      addLog(`Floor plate complete +${MT.PLATE_BONUS.toFixed(2)}`, "good");
      beep(660, 0.1, "triangle", 0.09);
      setTimeout(() => beep(990, 0.16, "triangle", 0.09), 90);
    }
    lastClean = s.clean;
    spawn();
  }

  function spawn() {
    if (used >= PIECES) { cur = null; return end(); }
    cur = make(next);
    next = pull();
    dropAt = now() + interval();
    if (hits(cellsOf(cur))) { cur = null; return end(); }
    updateHud();
  }

  // ---------- game flow ----------
  function newGame() {
    reset();
    state = "play";
    hideOverlay();
    beep(440, 0.06, "triangle", 0.06);
    spawn();
  }
  function end() {
    state = "over";
    updateHud();
    const s = MT.score(grid, violations);
    const [title, sub] = MT.verdict(s, violations);
    showOverlay(`
      <p class="kicker">Round over · ${used} pieces</p>
      <h2 class="verdict">${title}</h2>
      <p>${sub}</p>
      <p class="final"><span>${s.total.toFixed(2)}</span> / ${MT.TARGET_FAR.toFixed(2)} FAR</p>
      <p class="small">built ${s.far.toFixed(2)} · floor plates +${s.bonus.toFixed(2)} · rules −${s.penalty.toFixed(2)}</p>
      <button type="button" class="btn" data-act="start">Play again (R)</button>
      <a class="rules-link" href="rules.html">Not sure what went wrong? Rules explained →</a>`, "end");
    $("next-grid").innerHTML = "";
    $("next-label").textContent = "—";
    $("next-label").style.color = "";
  }
  function togglePause() {
    if (state === "play") {
      state = "paused";
      showOverlay(`<h2 class="verdict">Paused</h2><button type="button" class="btn" data-act="resume">Resume (P)</button>`);
    } else if (state === "paused") {
      state = "play";
      dropAt = now() + interval();
      hideOverlay();
    }
  }

  // ---------- DOM: overlay, HUD, log ----------
  const overlay = $("overlay");
  function showOverlay(html, cls = "") {
    overlay.innerHTML = html;
    overlay.className = `overlay ${cls}`;
    overlay.hidden = false;
    overlay.querySelector("button")?.focus({ preventScroll: true });
  }
  function hideOverlay() { overlay.hidden = true; }
  overlay.addEventListener("click", (e) => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if (act === "start") newGame();
    if (act === "resume") togglePause();
  });

  // Rule-break lines link to the matching rule on the rules page (opens in a new tab; the game auto-pauses).
  function addLog(text, kind, rule) {
    logItems.unshift({ text, kind, rule });
    logItems.length = Math.min(logItems.length, 40);
    $("log").innerHTML = logItems.slice(0, 7).map((l) => l.rule
      ? `<li class="${l.kind}"><a href="rules.html#${l.rule}" target="_blank" rel="noopener" title="What does this mean?">${l.text}<span class="why">why?</span></a></li>`
      : `<li class="${l.kind}">${l.text}</li>`).join("");
  }

  const METER_MAX = 7;
  $("meter-mark").style.left = `${(MT.TARGET_FAR / METER_MAX) * 100}%`;
  function updateHud() {
    const s = MT.score(grid, violations);
    $("far").textContent = s.total.toFixed(2);
    $("far").classList.toggle("hit", s.total >= MT.TARGET_FAR);
    $("meter-fill").style.width = `${Math.max(0, Math.min(1, s.total / METER_MAX)) * 100}%`;
    $("breakdown").textContent = `built ${s.far.toFixed(2)} · plates +${s.bonus.toFixed(2)} · rules −${s.penalty.toFixed(2)}`;
    $("left").textContent = PIECES - used;
    $("viol").textContent = violations;
    if (!logItems.length) $("log").innerHTML = "";
    // next piece preview
    const sh = SHAPES[next], pr = PROGRAMMES[sh.prog];
    $("next-grid").style.gridTemplateColumns = `repeat(${sh.m[0].length}, 1fr)`;
    $("next-grid").innerHTML = sh.m.flat().map((v) => `<i${v ? ` style="background:${pr.color}"` : ""}></i>`).join("");
    $("next-label").textContent = pr.label;
    $("next-label").style.color = pr.color;
  }

  // ---------- input ----------
  const held = {};
  function hold(code, fn) { fn(); held[code] = { since: now(), last: now(), fn }; }

  function handleHeld(t) {
    for (const code of Object.keys(held)) {
      if (!P.keyIsDown(Number(code))) { delete held[code]; continue; }
      const h = held[code];
      if (t - h.since > 170 && t - h.last > 45) { h.fn(); h.last = t; }
    }
  }

  function onKey() {
    const k = P.keyCode, ch = (P.key || "").toLowerCase();
    const arrows = [P.LEFT_ARROW, P.RIGHT_ARROW, P.UP_ARROW, P.DOWN_ARROW];
    const gameKey = arrows.includes(k) || ch === " " || ["x", "p", "r", "m"].includes(ch) || k === P.ESCAPE || k === P.ENTER;
    if (!gameKey) return true;                       // let the browser keep Cmd+R, Tab, etc.

    if (ch === "m") { muted = !muted; $("mute").textContent = muted ? "Sound: off (M)" : "Sound: on (M)"; return false; }
    if (state === "start") { if (k === P.ENTER || ch === " ") newGame(); return false; }
    if (state === "over") { if (ch === "r" || k === P.ENTER) newGame(); return false; }
    if (ch === "p" || k === P.ESCAPE) { togglePause(); return false; }
    if (state !== "play") return false;

    if (k === P.LEFT_ARROW) hold(k, () => move(-1, 0));
    else if (k === P.RIGHT_ARROW) hold(k, () => move(1, 0));
    else if (k === P.DOWN_ARROW) hold(k, softDrop);
    else if (k === P.UP_ARROW) rotate();
    else if (ch === " ") hardDrop();
    else if (ch === "x") skip();
    else if (ch === "r") newGame();
    return false;                                     // stop arrows and space scrolling the page
  }

  // touch / mouse buttons, with hold-to-repeat for moves
  const ACTS = { left: () => move(-1, 0), right: () => move(1, 0), down: softDrop, rot: rotate, drop: hardDrop, skip };
  document.querySelectorAll(".pad [data-act]").forEach((b) => {
    let timer = null;
    const stop = () => { clearTimeout(timer); clearInterval(timer); timer = null; };
    b.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      if (state === "start" || state === "over") { newGame(); return; }
      const fn = ACTS[b.dataset.act];
      fn();
      if (["left", "right", "down"].includes(b.dataset.act)) {
        timer = setTimeout(() => { timer = setInterval(fn, 60); }, 180);
      }
    });
    ["pointerup", "pointerleave", "pointercancel"].forEach((ev) => b.addEventListener(ev, stop));
  });
  $("mute").addEventListener("click", () => { muted = !muted; $("mute").textContent = muted ? "Sound: off (M)" : "Sound: on (M)"; });
  document.addEventListener("visibilitychange", () => { if (document.hidden && state === "play") togglePause(); });

  // ---------- drawing ----------
  function sizeBoard() {
    const narrow = innerWidth < 760;
    const availW = narrow ? innerWidth - 32 : Math.min(innerWidth - 32 - 320, 640);
    const availH = innerHeight - (narrow ? 250 : 110);
    cell = Math.max(14, Math.min(30, Math.floor(Math.min(availW / (COLS + 1.3), availH / (ROWS + 0.9)))));
    left = Math.round(cell * 1.3);
    bottom = Math.round(cell * 0.9);
  }
  const W = () => left + COLS * cell + 2;
  const H = () => ROWS * cell + bottom;
  const X = (c) => left + c * cell;
  const Y = (r) => r * cell;

  function drawSite(p) {
    // legal envelope, slightly lighter than the sky
    p.noStroke(); p.fill(ENV);
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) if (MT.inEnvelope(c, r)) p.rect(X(c), Y(r), cell, cell);

    // drawing grid
    p.stroke(GRID); p.strokeWeight(1);
    for (let c = 0; c <= COLS; c++) p.line(X(c), 0, X(c), Y(ROWS));
    for (let r = 0; r <= ROWS; r++) p.line(X(0), Y(r), X(COLS), Y(r));

    // setbacks: red hatch, continuous across cells
    p.stroke(255, 90, 90, 120); p.strokeWeight(1);
    const h = cell / 2;
    for (const c of [0, COLS - 1]) {
      for (let r = 0; r < ROWS; r++) {
        const x = X(c), y = Y(r);
        p.line(x, y + h, x + h, y);
        p.line(x, y + cell, x + cell, y);
        p.line(x + h, y + cell, x + cell, y + h);
      }
    }
    p.stroke(RED); p.strokeWeight(1.5);
    p.line(X(1), 0, X(1), Y(ROWS));
    p.line(X(COLS - 1), 0, X(COLS - 1), Y(ROWS));

    const ctx = p.drawingContext;
    ctx.setLineDash([6, 5]);
    p.stroke(INK); p.strokeWeight(1.5);
    // height limit
    const yMax = Y(ROWS - MT.MAX_FLOORS);
    p.line(X(1), yMax, X(COLS - 1), yMax);
    // sky-exposure plane: 45° from the top of floor 5 on the street side
    const x0 = X(1), y0 = Y(ROWS - MT.SKY_FROM);
    p.line(x0, y0, x0 + 3 * cell, y0 - 3 * cell);
    ctx.setLineDash([]);

    // labels
    p.noStroke(); p.textFont("VT323");
    p.fill(INK); p.textSize(Math.max(12, cell * 0.62));
    p.textAlign(p.RIGHT, p.BOTTOM);
    p.text("MAX 8 FLOORS", X(COLS - 1) - 4, yMax - 2);
    p.push();
    p.translate(x0 + 2.4 * cell, y0 - 2.4 * cell);
    p.rotate(-p.QUARTER_PI);
    p.textAlign(p.CENTER, p.BOTTOM);
    p.text("SKY PLANE", 0, -3);
    p.pop();

    p.fill(255, 90, 90, 200);
    for (const c of [0, COLS - 1]) {
      p.push();
      p.translate(X(c) + cell / 2, Y(4));
      p.rotate(p.HALF_PI);
      p.textAlign(p.LEFT, p.CENTER);
      p.text("SETBACK", 0, 0);
      p.pop();
    }

    // floor labels
    p.fill(DIM); p.textAlign(p.RIGHT, p.CENTER); p.textSize(Math.max(12, cell * 0.6));
    for (let f = 0; f < MT.MAX_FLOORS; f++) p.text(f === 0 ? "GF" : `${f}F`, left - 5, Y(ROWS - 1 - f) + cell / 2);

    // ground
    p.stroke(INK); p.strokeWeight(3);
    p.line(0, Y(ROWS) + 1, p.width, Y(ROWS) + 1);
    p.noStroke(); p.fill(DIM); p.textAlign(p.LEFT, p.TOP);
    p.text("◂ STREET", X(0), Y(ROWS) + 4);
    p.textAlign(p.RIGHT, p.TOP);
    p.text("REAR ▸", X(COLS), Y(ROWS) + 4);
  }

  function block(p, c, r, color, bad) {
    const x = X(c), y = Y(r);
    p.noStroke(); p.fill(color);
    p.rect(x + 1, y + 1, cell - 2, cell - 2, 2);
    p.fill(0, 0, 0, 45);
    p.rect(x + 1, y + cell - 5, cell - 2, 4, 0, 0, 2, 2);  // a slab edge
    if (bad) {
      p.stroke(PAPER); p.strokeWeight(2);
      p.line(x + 6, y + 6, x + cell - 6, y + cell - 6);
      p.line(x + cell - 6, y + 6, x + 6, y + cell - 6);
      p.noFill(); p.stroke(RED); p.strokeWeight(2);
      p.rect(x + 2, y + 2, cell - 4, cell - 4, 2);
    }
  }

  function drawPiece(p) {
    const color = PROGRAMMES[cur.prog].color;
    // ghost: where it will land, red if landing there breaks a rule
    const d = ghostDrop();
    const ghost = cellsOf(cur, 0, d);
    const bad = MT.checkPiece(cur.prog, ghost).length > 0;
    p.drawingContext.setLineDash([4, 4]);
    p.noFill(); p.strokeWeight(2); p.stroke(bad ? RED : color);
    for (const { c, r } of ghost) p.rect(X(c) + 3, Y(r) + 3, cell - 6, cell - 6, 2);
    p.drawingContext.setLineDash([]);
    for (const { c, r } of cellsOf(cur)) block(p, c, r, color, false);
  }

  new p5((p) => {
    P = p;
    p.setup = () => {
      sizeBoard();
      p.createCanvas(W(), H()).parent("board");
      p.pixelDensity(Math.min(2, window.devicePixelRatio || 1));
      reset();
      updateHud();
    };
    p.windowResized = () => { sizeBoard(); p.resizeCanvas(W(), H()); };
    p.keyPressed = onKey;
    p.draw = () => {
      const t = now();
      if (state === "play") {
        handleHeld(t);
        if (cur && t >= dropAt) { if (!move(0, 1)) lock(); else dropAt = t + interval(); }
      }
      p.push();
      if (t - shakeT < 260) { const k = (1 - (t - shakeT) / 260) * 5; p.translate(p.random(-k, k), p.random(-k, k)); }
      p.background(PAPER);
      drawSite(p);
      for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
        const g = grid[r][c];
        if (g) block(p, c, r, PROGRAMMES[g.prog].color, g.bad);
      }
      if (cur && state !== "over") drawPiece(p);
      p.pop();
      if (t - flashT < 350) { p.noStroke(); p.fill(255, 90, 90, 110 * (1 - (t - flashT) / 350)); p.rect(0, 0, p.width, p.height); }
    };
  });
})();
