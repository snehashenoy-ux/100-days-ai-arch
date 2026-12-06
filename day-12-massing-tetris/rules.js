// Massing Tetris: the site, the zoning envelope and the programme rules.
// Kept apart from the game loop so the rules are easy to read on GitHub.
//
// The board is a SECTION through the site. Each cell is one 3 m bay x one floor.
// grid[r][c]: r = 0 is the top of the sky, r = ROWS - 1 is the ground floor.

const MT = (() => {
  const COLS = 14;            // 1 setback + 12 plot + 1 setback
  const ROWS = 20;
  const PLOT = [1, 12];       // first and last buildable column
  const PLOT_W = PLOT[1] - PLOT[0] + 1;
  const MAX_FLOORS = 8;       // GF to 7F
  const SKY_FROM = 6;         // from floor 6 up, step back 1 column per floor on the street side (left)
  const TARGET_FAR = 5.0;
  const PENALTY = 0.25;       // FAR lost per broken rule
  const PLATE_BONUS = 0.10;   // FAR gained per completely filled floor
  const PIECES = 30;

  const floorOf = (r) => ROWS - 1 - r;
  const minColAt = (f) => PLOT[0] + Math.max(0, f - SKY_FROM + 1);

  // Why a single cell is illegal, or null if it sits inside the envelope.
  function cellIssue(c, r) {
    const f = floorOf(r);
    if (c < PLOT[0] || c > PLOT[1]) return "setback";
    if (f >= MAX_FLOORS) return "height";
    if (c < minColAt(f)) return "sky";
    return null;
  }
  const inEnvelope = (c, r) => cellIssue(c, r) === null;

  const PROGRAMMES = {
    retail:  { label: "Retail",  color: "#FF9F43", rule: "ground", note: "must touch the ground floor" },
    office:  { label: "Office",  color: "#4FD1FF", rule: null,     note: "anywhere inside the envelope" },
    housing: { label: "Housing", color: "#6EE7A8", rule: "upper",  note: "never on the ground floor" },
  };

  const SHAPES = {
    R4: { prog: "retail",  m: [[1, 1, 1, 1]] },
    R3: { prog: "retail",  m: [[1, 1, 1]] },
    O:  { prog: "office",  m: [[1, 1], [1, 1]] },
    L:  { prog: "office",  m: [[1, 0], [1, 0], [1, 1]] },
    J:  { prog: "office",  m: [[0, 1], [0, 1], [1, 1]] },
    T:  { prog: "housing", m: [[1, 1, 1], [0, 1, 0]] },
    S:  { prog: "housing", m: [[0, 1, 1], [1, 1, 0]] },
    Z:  { prog: "housing", m: [[1, 1, 0], [0, 1, 1]] },
  };

  const MESSAGES = {
    setback: "built in the setback",
    height:  "over the 8-floor limit",
    sky:     "through the sky plane",
    ground:  "not on the ground floor",
    upper:   "on the ground floor",
  };

  // All the rules one landed piece breaks (each type counts once per piece).
  function checkPiece(prog, cells) {
    const issues = new Set();
    for (const { c, r } of cells) {
      const i = cellIssue(c, r);
      if (i) issues.add(i);
    }
    const touchesGround = cells.some(({ r }) => floorOf(r) === 0);
    const rule = PROGRAMMES[prog].rule;
    if (rule === "ground" && !touchesGround) issues.add("ground");
    if (rule === "upper" && touchesGround) issues.add("upper");
    return [...issues];
  }

  // FAR = floor area / site area. Only cells inside the envelope count as floor area.
  function score(grid, violations) {
    let built = 0, clean = 0;
    for (let f = 0; f < MAX_FLOORS; f++) {
      const r = ROWS - 1 - f;
      let full = true;
      for (let c = minColAt(f); c <= PLOT[1]; c++) {
        if (grid[r][c]) built++; else full = false;
      }
      if (full) clean++;
    }
    const far = built / PLOT_W;
    const bonus = clean * PLATE_BONUS;
    const penalty = violations * PENALTY;
    return { built, far, clean, bonus, penalty, total: far + bonus - penalty };
  }

  function verdict(s, violations) {
    if (violations >= 3) return ["Over-built", `${violations} rules broken. The city would like a word.`];
    if (s.total >= TARGET_FAR) return ["Zoning-perfect", "Target FAR reached inside the envelope."];
    return ["Under-used site", `${(TARGET_FAR - s.total).toFixed(2)} FAR left on the table.`];
  }

  return {
    COLS, ROWS, PLOT, PLOT_W, MAX_FLOORS, SKY_FROM, TARGET_FAR, PENALTY, PLATE_BONUS, PIECES,
    PROGRAMMES, SHAPES, MESSAGES,
    floorOf, minColAt, cellIssue, inEnvelope, checkPiece, score, verdict,
  };
})();
