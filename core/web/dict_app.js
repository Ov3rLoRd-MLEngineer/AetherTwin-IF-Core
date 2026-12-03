"use strict";
// Dictionnaire Æther : page du module dict_lab. Tout ce qui est affiché vient de la base locale (JMdict, CC-CEDICT,
// Wiktionnaire, KANJIDIC2, RADKFILE, KanjiVG, Tatoeba) par les commandes du module ; la page ne devine aucun sens.
// Construite nœud par nœud, sans HTML en texte. Le son utilise seulement les voix installées sur ce PC.

(function dictApp() {
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = text; return n; };
  const svgEl = (tag, attrs) => { const n = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v); return n; };
  const LANG_NAMES = { ja: "japonais", zh: "chinois", ko: "coréen", vi: "vietnamien", th: "thaï" };
  const SPEECH = { ja: "ja", zh: "zh", ko: "ko", vi: "vi", th: "th" };

  // ---------- Hub ----------
  const MODULE = "dict_lab";
  let activated = false;
  let queue = Promise.resolve();
  async function post(path, body) {
    const r = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body || {}) });
    const data = await r.json().catch(() => ({}));
    if (!r.ok) { const e = new Error(data.detail || `erreur ${r.status}`); e.status = r.status; throw e; }
    return data;
  }
  async function send(command, payload) {
    if (!activated) { await post(`/modules/${MODULE}/activate`); activated = true; }
    let reply;
    try { reply = await post(`/modules/${MODULE}/command/${command}`, payload); }
    catch (e) {
      if (e instanceof TypeError) throw new Error("Hub injoignable : lance AetherTwin, puis rouvre le dictionnaire");
      if (e.status !== 409) throw e;
      await post(`/modules/${MODULE}/activate`);
      reply = await post(`/modules/${MODULE}/command/${command}`, payload);
    }
    if (!reply.ok) throw new Error((reply.error || "erreur du module").replace(/^\w+Error: /, ""));
    return reply.result;
  }
  function call(command, payload = {}) {
    const run = queue.then(() => send(command, payload));
    queue = run.catch(() => {});
    return run;
  }

  // ---------- romaji → kana (même table que modules/dict_lab/kana.py) ----------
  const ROMAJI = {
    kya: "きゃ", kyu: "きゅ", kyo: "きょ", sha: "しゃ", shu: "しゅ", sho: "しょ", she: "しぇ", sya: "しゃ", syu: "しゅ", syo: "しょ",
    cha: "ちゃ", chu: "ちゅ", cho: "ちょ", che: "ちぇ", tya: "ちゃ", tyu: "ちゅ", tyo: "ちょ", nya: "にゃ", nyu: "にゅ", nyo: "にょ",
    hya: "ひゃ", hyu: "ひゅ", hyo: "ひょ", mya: "みゃ", myu: "みゅ", myo: "みょ", rya: "りゃ", ryu: "りゅ", ryo: "りょ",
    gya: "ぎゃ", gyu: "ぎゅ", gyo: "ぎょ", ja: "じゃ", ju: "じゅ", jo: "じょ", je: "じぇ", jya: "じゃ", jyu: "じゅ", jyo: "じょ",
    zya: "じゃ", zyu: "じゅ", zyo: "じょ", bya: "びゃ", byu: "びゅ", byo: "びょ", pya: "ぴゃ", pyu: "ぴゅ", pyo: "ぴょ",
    dya: "ぢゃ", dyu: "ぢゅ", dyo: "ぢょ", shi: "し", chi: "ち", tsu: "つ", dzu: "づ", fa: "ふぁ", fi: "ふぃ", fe: "ふぇ", fo: "ふぉ",
    fu: "ふ", ti: "てぃ", di: "でぃ", tu: "とぅ", du: "どぅ", wi: "うぃ", we: "うぇ", va: "ゔぁ", vi: "ゔぃ", vu: "ゔ", ve: "ゔぇ", vo: "ゔぉ",
    ka: "か", ki: "き", ku: "く", ke: "け", ko: "こ", sa: "さ", si: "し", su: "す", se: "せ", so: "そ", ta: "た", te: "て", to: "と",
    na: "な", ni: "に", nu: "ぬ", ne: "ね", no: "の", ha: "は", hi: "ひ", hu: "ふ", he: "へ", ho: "ほ", ma: "ま", mi: "み", mu: "む",
    me: "め", mo: "も", ya: "や", yu: "ゆ", yo: "よ", ra: "ら", ri: "り", ru: "る", re: "れ", ro: "ろ", la: "ら", li: "り", lu: "る",
    le: "れ", lo: "ろ", wa: "わ", wo: "を", ga: "が", gi: "ぎ", gu: "ぐ", ge: "げ", go: "ご", za: "ざ", ji: "じ", zi: "じ", zu: "ず",
    ze: "ぜ", zo: "ぞ", da: "だ", de: "で", do: "ど", ba: "ば", bi: "び", bu: "ぶ", be: "べ", bo: "ぼ", pa: "ぱ", pi: "ぴ", pu: "ぷ",
    pe: "ぺ", po: "ぽ", xa: "ぁ", xi: "ぃ", xu: "ぅ", xe: "ぇ", xo: "ぉ", xya: "ゃ", xyu: "ゅ", xyo: "ょ", xtsu: "っ", xtu: "っ",
    nn: "ん", "n'": "ん", a: "あ", i: "い", u: "う", e: "え", o: "お", "-": "ー",
  };
  const KEYS = Object.keys(ROMAJI).sort((a, b) => b.length - a.length);
  const CONS = "bcdfghjklmpqrstvwxyz";
  // `final` : la saisie est finie (un n en fin de mot devient ん) ; sinon on attend la suite (« n » → « na »…)
  function romajiToKana(text, final) {
    const src = text.toLowerCase();
    let out = "", i = 0;
    while (i < src.length) {
      const c = src[i];
      if (CONS.includes(c) && c !== "n" && src[i + 1] === c) { out += "っ"; i += 1; continue; }
      if (c === "n" && src[i + 1] === "n" && i + 2 < src.length && "aiueoy".includes(src[i + 2])) { out += "ん"; i += 1; continue; }
      if (c === "n" && ((i + 1 === src.length && final) || (i + 1 < src.length && CONS.includes(src[i + 1]) && !"ny".includes(src[i + 1])))) { out += "ん"; i += 1; continue; }
      const key = KEYS.find((k) => src.startsWith(k, i));
      if (key && !(key === "nn" && !final && i + 2 === src.length)) { out += ROMAJI[key]; i += key.length; continue; }
      out += text[i]; i += 1;
    }
    return out;
  }

  // ---------- état ----------
  const state = { input: "kana", view: "home", stack: [], results: [], current: null, speakText: "", speakLang: "", radicals: null, selected: [] };
  const view = $("view"), foot = $("foot"), query = $("query"), langSel = $("lang");
  const history = JSON.parse(localStorage.getItem("dict_lab.history") || "[]");
  function remember(text) {
    const i = history.indexOf(text);
    if (i >= 0) history.splice(i, 1);
    history.unshift(text);
    history.length = Math.min(history.length, 100);
    localStorage.setItem("dict_lab.history", JSON.stringify(history));
  }
  function say(text, warn) { foot.textContent = text || ""; foot.classList.toggle("warn", !!warn); }
  function setSpeak(text, lang) { state.speakText = text || ""; state.speakLang = lang || ""; }

  function show(name, render, push = true) {
    if (push && state.view !== name) state.stack.push({ view: state.view, render: state.render });
    state.view = name; state.render = render;
    view.replaceChildren();
    document.querySelectorAll(".func-row button").forEach((b) => b.classList.toggle("on", b.dataset.fn === name));
    document.querySelectorAll("#tabs button[data-view]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.view === name)));
    render();
  }
  function back() {
    const prev = state.stack.pop();
    if (prev && prev.render) show(prev.view, prev.render, false); else home(false);
  }
  async function guard(fn) {
    try { await fn(); }
    catch (e) { say(e.message, true); }
  }

  // ---------- saisie ----------
  function setInput(mode) {
    state.input = mode;
    document.querySelectorAll("#tabs button[data-input]").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.input === mode)));
    if (state.view === "examples" || state.view === "analyze") return;
    $("search-label").textContent = mode === "kana" ? "見出し語" : "ABC";
  }
  query.addEventListener("input", () => {
    if (state.input !== "kana" || state.view === "analyze") return;
    const v = query.value;
    const conv = romajiToKana(v, false);
    if (conv !== v) { query.value = conv; }
  });
  query.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); submit(); } });
  $("go").addEventListener("click", submit);
  function currentText() {
    const v = query.value.trim();
    return state.input === "kana" ? romajiToKana(v, true) : v;
  }
  function submit() {
    const text = currentText();
    if (state.input === "kana") query.value = text;
    if (!text) { say("Tape un mot (romaji, kana, sinogrammes, hangeul, vietnamien, thaï) ou un sens en français."); return; }
    if (state.view === "examples") return examples(text);
    if (state.view === "analyze") return analyze(text);
    if (state.view === "kanji" && [...text].length === 1) return kanji(text);
    return search(text);
  }

  // ---------- accueil ----------
  const TILES = [
    { t: "和仏・和英", s: "japonais → français / anglais (JMdict, Wiktionnaire)", c: "#c0392b", go: () => focusLang("ja", "kana") },
    { t: "中法・中英", s: "chinois (CC-CEDICT, Wiktionnaire) ; pinyin sans tons", c: "#d35400", go: () => focusLang("zh", "abc") },
    { t: "한불・한영", s: "coréen (Wiktionnaire fr, puis en)", c: "#2471a3", go: () => focusLang("ko", "abc") },
    { t: "Việt", s: "vietnamien (Wiktionnaire fr, puis en)", c: "#1e8449", go: () => focusLang("vi", "abc") },
    { t: "ไทย", s: "thaï (Wiktionnaire fr, puis en)", c: "#7d3c98", go: () => focusLang("th", "abc") },
    { t: "仏→", s: "recherche inverse : un mot français ou anglais", c: "#5d6d7e", go: () => focusLang("", "abc") },
    { t: "漢字", s: "fiche de kanji, ordre des traits (KANJIDIC2, KanjiVG)", c: "#b7950b", go: () => kanjiHome() },
    { t: "部首", s: "trouver un kanji par ses clés", c: "#a04000", go: () => radicals() },
    { t: "手書き", s: "écrire un kanji à la souris ou au stylet", c: "#117a65", go: () => hand() },
    { t: "例文", s: "phrases d'exemple traduites (Tatoeba)", c: "#1f618d", go: () => examplesHome() },
    { t: "成句・解析", s: "découper une phrase, sens de chaque mot", c: "#6c3483", go: () => analyzeHome() },
    { t: "ふりがな", s: "lectures au-dessus des kanji d'un texte collé", c: "#943126", go: () => furiganaHome() },
    { t: "暗記", s: "cartes de révision (répétition espacée)", c: "#1a5276", go: () => cardsHome() },
    { t: "履歴", s: "mots déjà cherchés", c: "#566573", go: () => historyView() },
  ];
  function focusLang(lang, input) { langSel.value = lang; setInput(input); home(); query.focus(); say(lang ? `Recherche en ${LANG_NAMES[lang]}.` : "Recherche inverse : tape un mot français ou anglais."); }
  function home(push = true) {
    show("home", () => {
      const grid = el("div", "tiles");
      for (const t of TILES) {
        const b = el("button", "tile");
        const band = el("div", "band"); band.style.background = t.c;
        b.append(band, el("b", null, t.t), el("span", null, t.s));
        b.addEventListener("click", t.go);
        grid.append(b);
      }
      view.append(grid, el("div", "home-note", "Les sens viennent des dictionnaires installés sur ce PC ; un mot absent est dit absent. Les agents ont les mêmes outils (serveur MCP « aethertwin_dico »)."));
    }, push);
  }

  // ---------- recherche ----------
  async function search(text) {
    await guard(async () => {
      say("Recherche…");
      const r = await call("lookup", { text, lang: langSel.value || undefined });
      remember(text);
      state.results = r.resultats;
      show("search", () => renderResults(r));
      say(r.trouve ? `${r.resultats.length} résultat(s) pour « ${r.requete} » (${r.recherche})` : `« ${r.requete} » : absent des dictionnaires locaux`, !r.trouve);
    });
  }
  function firstGloss(e) {
    const fr = e.sens.find((s) => s.langue === "fr");
    return (fr || e.sens[0] || {}).sens || "";
  }
  function renderResults(r) {
    if (!r.trouve) {
      const box = el("div", "none");
      box.append(el("b", null, `« ${r.requete} » n'est dans aucun des dictionnaires installés.`),
        el("div", null, "Essaie la forme de base (dictionnaire), une autre orthographe, ou une autre langue. Rien n'est inventé ici."));
      const mt = el("button", "btn", "Proposer une traduction automatique (modèle local)");
      mt.title = "Demande au modèle local du Hub : ce n'est pas un dictionnaire, la réponse est marquée comme telle";
      mt.addEventListener("click", () => machine(box, mt, { text: r.requete, lang: langSel.value || undefined }));
      box.append(mt);
      view.append(box);
      setSpeak(r.requete, langSel.value || "");
      return;
    }
    const wrap = el("div", "split"), list = el("div", "list"), detail = el("div", "detail");
    r.resultats.forEach((e, i) => {
      const b = el("button");
      b.append(el("span", "w", e.mot), el("span", "r", e.lecture && e.lecture !== e.mot ? e.lecture : (e.romanisation || "")), el("span", "g", firstGloss(e)));
      b.addEventListener("click", () => { list.querySelectorAll("button").forEach((x) => x.classList.remove("on")); b.classList.add("on"); entry(detail, e); });
      list.append(b);
      if (i === 0) { b.classList.add("on"); entry(detail, e); }
    });
    wrap.append(list, detail);
    view.append(wrap);
  }
  function entry(box, e) {
    box.replaceChildren();
    state.current = e;
    setSpeak(e.langue === "ja" && e.lecture ? e.lecture : e.mot, e.langue);
    const h = el("div", "headword", e.mot);
    if (e.lecture && e.lecture !== e.mot) h.append(el("span", "rd", `【${e.lecture}】`));
    const meta = el("div", "meta");
    meta.append(el("span", "tag", LANG_NAMES[e.langue] || e.langue));
    if (e.romanisation) meta.append(el("span", "tag", e.romanisation));
    if (e.nature) meta.append(el("span", "tag", e.nature));
    if (e.courant) meta.append(el("span", "tag common", "courant"));
    if (e.niveau) { const t = el("span", "tag lvl", e.niveau); t.title = `Niveau d'après : ${e.niveau_source}`; meta.append(t); }
    if (e.traditionnel) meta.append(el("span", "tag", `trad. ${e.traditionnel}`));
    if (e.hanja) meta.append(el("span", "tag", `hanja ${[].concat(e.hanja).join("、")}`));
    if (e.formes && e.formes.length) meta.append(el("span", "tag", `aussi ${e.formes.join("、")}`));
    if (e.lectures && e.lectures.length) meta.append(el("span", "tag", `lu aussi ${e.lectures.join("、")}`));
    meta.append(el("span", "tag src", e.source));
    const ol = el("ol", "senses");
    for (const s of [...e.sens].sort((a, b) => (a.langue !== "fr") - (b.langue !== "fr"))) {
      const li = el("li");
      li.append(el("span", `gl ${s.langue}`, s.langue), document.createTextNode(s.sens));
      if (s.notes) li.append(el("span", "pos", `(${s.notes})`));
      ol.append(li);
    }
    box.append(h, meta);
    if (e.accent && e.accent.length) box.append(pitch(e.lecture || e.mot, e.accent));
    box.append(ol);
    if (e.sens.length && !e.sens.some((s) => s.langue === "fr")) {
      const mt = el("button", "btn", "Sens en français (traduction automatique)");
      mt.title = "Le modèle local traduit les sens anglais ; le résultat est marqué comme traduction automatique";
      mt.addEventListener("click", () => machine(box, mt, { text: e.mot, lang: e.langue, sens: e.sens.map((s) => s.sens) }));
      box.append(mt);
    }
    const kanjis = [...new Set([...e.mot].filter((c) => /[㐀-鿿豈-﫿]/.test(c)))];
    const chips = el("div", "chips");
    for (const c of kanjis) {
      const b = el("button", "chip", c); b.title = "Fiche du kanji";
      b.addEventListener("click", () => kanji(c));
      chips.append(b);
    }
    const ex = el("button", "chip", "例文 exemples");
    ex.addEventListener("click", () => examples(e.mot, e.langue));
    const sp = el("button", "chip", "♪ son");
    sp.addEventListener("click", speak);
    const card = el("button", "chip", hasCard(e) ? "暗記 ✓ dans les cartes" : "＋ 暗記 carte");
    card.addEventListener("click", () => { addCard(e); card.textContent = "暗記 ✓ dans les cartes"; say(`« ${e.mot} » ajouté aux cartes de révision.`); });
    chips.append(ex, sp, card);
    box.append(chips);
  }

  // ---------- accent tonal (Kanjium) ----------
  const SMALL = "ゃゅょぁぃぅぇぉゎャュョァィゥェォヮ";
  function moras(reading) {
    const out = [];
    for (const c of reading) { if (SMALL.includes(c) && out.length) out[out.length - 1] += c; else out.push(c); }
    return out;
  }
  // 0 : plat (bas puis haut, sans chute) ; 1 : haut puis bas ; n : bas, haut jusqu'à la n-ième more, puis chute
  function pitch(reading, accents) {
    const wrap = el("div");
    for (const n of accents) {
      const m = moras(reading), row = el("div", "pitch");
      m.forEach((mo, i) => {
        const high = n === 1 ? i === 0 : (i > 0 && (n === 0 || i < n));
        const s = el("span", high ? "hi" : "lo", mo);
        if (n > 0 && i === n - 1) s.classList.add("drop");
        row.append(s);
      });
      const label = n === 0 ? "plat (heiban)" : n === 1 ? "chute après la 1re more (atamadaka)" : n === m.length ? `chute après la dernière more (odaka) [${n}]` : `chute après la ${n}e more (nakadaka) [${n}]`;
      wrap.append(row, el("span", "pitch-row", ` ${label}`), el("br"));
    }
    wrap.append(el("span", "pitch-row", "accent tonal : Kanjium (CC BY-SA 4.0)"));
    return wrap;
  }

  // ---------- traduction automatique (modèle local, marquée comme telle) ----------
  async function machine(box, button, payload) {
    button.disabled = true;
    say("Le modèle local traduit… (ce n'est pas le dictionnaire)");
    await guard(async () => {
      const r = await call("traduire", payload);
      const out = el("div", "machine");
      if (r.sens_fr) {
        out.append(el("b", null, "Sens en français — traduction automatique"));
        const ol = el("ol", "senses");
        for (const s of r.sens_fr) ol.append(el("li", null, s));
        out.append(ol);
      } else {
        out.append(el("b", null, r.traduction ? `Traduction automatique : ${r.traduction}` : "Le modèle local ne connaît pas ce mot non plus."));
      }
      out.append(el("span", "warn-line", r.avertissement));
      button.replaceWith(out);
      say("Traduction automatique affichée (à vérifier).", true);
    });
    button.disabled = false;
  }

  // ---------- furigana ----------
  function furiganaHome() {
    show("furigana", () => {
      const ta = el("textarea", "sentence"); ta.placeholder = "Colle un texte japonais : les lectures s'affichent au-dessus des kanji.";
      ta.value = state.furiText || query.value;
      const go = el("button", "btn main", "ふりがな afficher les lectures");
      const out = el("div", "furi");
      go.addEventListener("click", () => furigana(ta.value, out));
      ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && e.ctrlKey) { e.preventDefault(); furigana(ta.value, out); } });
      view.append(ta, go, out);
      if (ta.value.trim()) furigana(ta.value, out);
      ta.focus();
    });
    $("search-label").textContent = "ふりがな";
  }
  async function furigana(text, out) {
    text = (text || "").trim();
    if (!text) return;
    state.furiText = text;
    await guard(async () => {
      const r = await call("furigana", { text });
      out.replaceChildren();
      for (const p of r.morceaux) {
        if (p.lecture) { const rb = el("ruby", null, p.texte); rb.append(el("rp", null, "("), el("rt", null, p.lecture), el("rp", null, ")")); out.append(rb); }
        else out.append(document.createTextNode(p.texte));
      }
      setSpeak(text, "ja");
      say(`Lectures : ${r.decoupage}${r.sans_lecture.length ? ` — sans lecture connue : ${r.sans_lecture.join("、")}` : ""}`, r.sans_lecture.length > 0);
    });
  }

  // ---------- cartes de révision (répétition espacée, gardées dans ce navigateur) ----------
  const DAY = 86400000;
  const cards = JSON.parse(localStorage.getItem("dict_lab.cards") || "[]");
  const saveCards = () => localStorage.setItem("dict_lab.cards", JSON.stringify(cards));
  const cardId = (e) => `${e.langue}|${e.mot}|${e.lecture || ""}`;
  function hasCard(e) { return cards.some((c) => c.id === cardId(e)); }
  function addCard(e) {
    if (hasCard(e)) return false;
    const fr = e.sens.filter((s) => s.langue === "fr").map((s) => s.sens);
    cards.push({ id: cardId(e), mot: e.mot, lecture: e.lecture || e.romanisation || "", langue: e.langue,
      sens: (fr.length ? fr : e.sens.map((s) => s.sens)).slice(0, 4), source: e.source, accent: e.accent || [],
      due: Date.now(), interval: 0, ease: 2.5, reps: 0 });
    saveCards();
    return true;
  }
  // SM-2 simplifié : 0 = à revoir (demain au plus tard : 10 min), 3 = difficile, 4 = bien, 5 = facile
  function grade(c, q) {
    if (q < 3) { c.reps = 0; c.interval = 0; c.due = Date.now() + 10 * 60000; }
    else {
      c.reps += 1;
      c.interval = c.reps === 1 ? 1 : c.reps === 2 ? 3 : Math.round(c.interval * c.ease * (q === 3 ? 0.8 : q === 5 ? 1.3 : 1));
      c.ease = Math.max(1.3, c.ease + 0.1 - (5 - q) * (0.08 + (5 - q) * 0.02));
      c.due = Date.now() + c.interval * DAY;
    }
    saveCards();
  }
  function cardsHome() {
    show("cards", () => {
      const due = cards.filter((c) => c.due <= Date.now());
      view.append(el("h3", null, "暗記 cartes de révision"),
        el("div", null, `${cards.length} carte(s), ${due.length} à réviser maintenant. Les cartes restent dans ce navigateur ; les sens viennent du dictionnaire.`));
      const row = el("div", "chips");
      const rev = el("button", "btn main", `Réviser (${due.length})`);
      rev.disabled = !due.length;
      rev.addEventListener("click", () => review());
      const fromHist = el("button", "btn", "Ajouter les mots de l'historique");
      fromHist.addEventListener("click", () => cardsFromHistory());
      const clear = el("button", "btn", "Tout effacer");
      clear.addEventListener("click", () => { if (confirm("Effacer toutes les cartes de révision ?")) { cards.length = 0; saveCards(); cardsHome(); } });
      row.append(rev, fromHist, clear);
      view.append(row);
      const list = el("div", "chips");
      for (const c of [...cards].sort((a, b) => a.due - b.due)) {
        const b = el("button", "chip", c.mot);
        b.title = `${c.lecture} — prochaine révision : ${new Date(c.due).toLocaleDateString("fr-FR")}`;
        b.addEventListener("click", () => { query.value = c.mot; search(c.mot); });
        list.append(b);
      }
      view.append(list);
    });
  }
  async function cardsFromHistory() {
    let added = 0;
    await guard(async () => {
      for (const h of history.slice(0, 40)) {
        say(`Cartes : « ${h} »…`);
        const r = await call("lookup", { text: h, limit: 1 });
        if (r.trouve && r.recherche !== "sens" && addCard(r.resultats[0])) added += 1;
      }
    });
    cardsHome();
    say(`${added} carte(s) ajoutée(s) depuis l'historique (mots trouvés au dictionnaire seulement).`);
  }
  function review() {
    const due = cards.filter((c) => c.due <= Date.now()).sort((a, b) => a.due - b.due);
    if (!due.length) { cardsHome(); say("Rien à réviser pour l'instant."); return; }
    const c = due[0];
    show("cards", () => {
      const box = el("div", "card"), front = el("div", "front", c.mot), back = el("div", "back");
      box.append(front, el("div", "pitch-row", `${due.length} carte(s) à réviser`));
      const showBtn = el("button", "btn main", "Montrer la réponse");
      showBtn.addEventListener("click", () => {
        showBtn.remove();
        if (c.lecture && c.lecture !== c.mot) back.append(el("div", "headword", c.lecture));
        if (c.langue === "ja" && c.accent.length && c.lecture) back.append(pitch(c.lecture, c.accent));
        const ol = el("ol", "senses"); for (const s of c.sens) ol.append(el("li", null, s)); back.append(ol, el("span", "tag src", c.source));
        const g = el("div", "grades");
        for (const [q, t] of [[0, "À revoir"], [3, "Difficile"], [4, "Bien"], [5, "Facile"]]) {
          const b = el("button", q === 4 ? "btn main" : "btn", t);
          b.addEventListener("click", () => { grade(c, q); review(); });
          g.append(b);
        }
        back.append(g);
        setSpeak(c.langue === "ja" && c.lecture ? c.lecture : c.mot, c.langue);
      });
      box.append(back, showBtn);
      view.append(box);
    }, state.view !== "cards");
  }

  // ---------- kanji ----------
  function kanjiHome() {
    setInput("abc");
    show("kanji", () => {
      view.append(el("div", "none", "Tape un kanji puis Entrée, ou passe par 部首 (clés) ou 手書き (écriture à la main)."));
    });
    query.value = ""; query.focus();
  }
  async function kanji(char) {
    await guard(async () => {
      const k = await call("kanji", { char });
      show("kanji", () => renderKanji(k));
      say(k.trouve ? `${k.caractere} : ${k.traits} traits — ${k.source}` : `${k.caractere} : absent de KANJIDIC2`, !k.trouve);
    });
  }
  function renderKanji(k) {
    if (!k.trouve) { view.append(el("div", "none", k.message)); return; }
    setSpeak((k.kun[0] || k.on[0] || k.caractere).replace(/[.-]/g, ""), "ja");
    const grid = el("div", "kanji-grid"), left = el("div"), right = el("div");
    const svg = svgEl("svg", { class: "kanji-svg", viewBox: "0 0 109 109" });
    svg.append(svgEl("line", { x1: 54.5, y1: 0, x2: 54.5, y2: 109 }), svgEl("line", { x1: 0, y1: 54.5, x2: 109, y2: 54.5 }));
    const paths = k.chemins.map((d) => svgEl("path", { d }));
    for (const d of k.chemins) svg.append(svgEl("path", { d, class: "ghost" }));
    paths.forEach((p) => svg.append(p));
    k.chemins.forEach((d, i) => {
      const m = /M\s*([-\d.]+)[ ,]+([-\d.]+)/.exec(d);
      if (m) { const t = svgEl("text", { x: +m[1] - 4, y: +m[2] - 1 }); t.textContent = String(i + 1); svg.append(t); }
    });
    left.append(svg);
    const ctrl = el("div", "ctrl"), play = el("button", null, "▶ ordre des traits");
    play.addEventListener("click", () => animate(paths));
    ctrl.append(play);
    if (!k.chemins.length) ctrl.append(el("span", "pos", "tracé absent de KanjiVG"));
    left.append(ctrl);
    const big = el("div", "headword", k.caractere);
    const dl = el("dl", "kv");
    const row = (t, v) => { if (v && (!Array.isArray(v) || v.length)) { dl.append(el("dt", null, t), el("dd", null, Array.isArray(v) ? v.join("、") : String(v))); } };
    row("音読み (on)", k.on); row("訓読み (kun)", k.kun); row("sens", k.sens_fr.length ? k.sens_fr : k.sens_en);
    if (k.sens_fr.length && k.sens_en.length) row("sens (en)", k.sens_en);
    row("traits", k.traits); row("niveau scolaire", k.niveau_scolaire); row("fréquence", k.frequence ? `${k.frequence}e` : "");
    row("nanori", k.nanori); row("pinyin", k.pinyin); row("coréen", k.coreen); row("vietnamien", k.vietnamien);
    const chips = el("div", "chips");
    for (const c of k.cles) {
      const b = el("button", "chip", c); b.title = "Kanji avec cette clé";
      b.addEventListener("click", () => { state.selected = [c]; radicals(); });
      chips.append(b);
    }
    const words = el("button", "chip", "mots avec ce kanji");
    words.addEventListener("click", () => { langSel.value = "ja"; search(k.caractere); });
    const ex = el("button", "chip", "例文");
    ex.addEventListener("click", () => examples(k.caractere, "ja"));
    right.append(big, dl, el("h3", null, "clés"), chips);
    const more = el("div", "chips"); more.append(words, ex); right.append(more);
    grid.append(left, right);
    view.append(grid);
    animate(paths);
  }
  let animToken = 0;
  // ordre des traits : chaque trait se dessine à son tour (pas à pas, sans transition CSS)
  function animate(paths) {
    const token = ++animToken;
    const lens = paths.map((p) => p.getTotalLength());
    paths.forEach((p, i) => { p.style.strokeDasharray = `${lens[i]}`; p.style.strokeDashoffset = `${lens[i]}`; });
    let i = 0, done = 0;
    const tick = () => {
      if (token !== animToken || i >= paths.length) return;
      done = Math.min(lens[i], done + 4);
      paths[i].style.strokeDashoffset = `${lens[i] - done}`;
      if (done >= lens[i]) { i += 1; done = 0; setTimeout(tick, 140); } else setTimeout(tick, 16);
    };
    setTimeout(tick, 150);
  }

  // ---------- clés (部首) ----------
  async function radicals() {
    await guard(async () => {
      if (!state.radicals) state.radicals = await call("radicals");
      show("radicals", renderRadicals);
    });
  }
  function renderRadicals() {
    const wrap = el("div", "rad-wrap"), list = el("div", "rad-list"), out = el("div", "rad-out");
    const buttons = new Map();
    let last = -1;
    for (const r of state.radicals) {
      if (r.traits !== last) { list.append(el("span", "n", String(r.traits))); last = r.traits; }
      const b = el("button", state.selected.includes(r.cle) ? "sel" : null, r.cle);
      b.addEventListener("click", () => {
        const i = state.selected.indexOf(r.cle);
        if (i >= 0) state.selected.splice(i, 1); else state.selected.push(r.cle);
        refresh();
      });
      buttons.set(r.cle, b);
      list.append(b);
    }
    const clear = el("button", "btn", "effacer");
    clear.addEventListener("click", () => { state.selected = []; refresh(); });
    async function refresh() {
      for (const [k, b] of buttons) { b.classList.toggle("sel", state.selected.includes(k)); b.disabled = false; }
      out.replaceChildren(el("h3", null, "kanji"), clear);
      if (!state.selected.length) { out.append(el("div", "pos", "Choisis une ou plusieurs clés.")); say("部首 : choisis les clés que tu vois dans le kanji."); return; }
      await guard(async () => {
        const r = await call("by_radicals", { keys: state.selected });
        const possible = new Set(r.cles_possibles);
        for (const [k, b] of buttons) b.disabled = !state.selected.includes(k) && !possible.has(k);
        const chips = el("div", "chips");
        for (const c of r.kanji) {
          const b = el("button", "chip big", c);
          b.addEventListener("click", () => kanji(c));
          chips.append(b);
        }
        out.append(chips);
        say(`${r.total} kanji avec ${state.selected.join(" + ")} (RADKFILE)`);
      });
    }
    wrap.append(list, out);
    view.append(wrap);
    refresh();
  }

  // ---------- écriture à la main ----------
  function hand() {
    show("hand", () => {
      const wrap = el("div", "hand"), left = el("div"), right = el("div");
      const canvas = el("canvas"); canvas.width = 290; canvas.height = 290;
      const ctx = canvas.getContext("2d");
      const strokes = [];
      let cur = null;
      const draw = () => {
        ctx.clearRect(0, 0, 290, 290);
        ctx.strokeStyle = "#eceef3"; ctx.setLineDash([4, 4]); ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(145, 0); ctx.lineTo(145, 290); ctx.moveTo(0, 145); ctx.lineTo(290, 145); ctx.stroke();
        ctx.setLineDash([]); ctx.strokeStyle = "#1b1d22"; ctx.lineWidth = 7; ctx.lineCap = "round"; ctx.lineJoin = "round";
        for (const s of strokes.concat(cur ? [cur] : [])) {
          ctx.beginPath(); s.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); if (s.length === 1) ctx.lineTo(s[0][0] + 0.1, s[0][1]); ctx.stroke();
        }
      };
      const pos = (e) => { const r = canvas.getBoundingClientRect(); return [(e.clientX - r.left) * 290 / r.width, (e.clientY - r.top) * 290 / r.height]; };
      canvas.addEventListener("pointerdown", (e) => { canvas.setPointerCapture(e.pointerId); cur = [pos(e)]; draw(); });
      canvas.addEventListener("pointermove", (e) => { if (cur) { cur.push(pos(e)); draw(); } });
      const end = () => { if (cur) { strokes.push(cur); cur = null; draw(); recognize(); } };
      canvas.addEventListener("pointerup", end);
      canvas.addEventListener("pointercancel", end);
      const cands = el("div", "chips");
      async function recognize() {
        if (!strokes.length) { cands.replaceChildren(); return; }
        await guard(async () => {
          const r = await call("handwriting", { strokes: strokes.map((s) => s.map(([x, y]) => [Math.round(x * 10) / 10, Math.round(y * 10) / 10])) });
          cands.replaceChildren();
          for (const c of r.candidats) {
            const b = el("button", "chip big", c.kanji); b.title = `ressemblance ${Math.round(c.score * 100)} %`;
            b.addEventListener("click", () => kanji(c.kanji));
            cands.append(b);
          }
          say(`${r.traits} trait(s) — candidats les plus proches (ordre et sens des traits comptent)`);
        });
      }
      const ctrl = el("div", "ctrl"), undo = el("button", null, "↶ dernier trait"), clear = el("button", null, "effacer"), ins = el("button", null, "→ saisie");
      undo.addEventListener("click", () => { strokes.pop(); draw(); recognize(); });
      clear.addEventListener("click", () => { strokes.length = 0; draw(); recognize(); });
      ins.addEventListener("click", () => { const c = cands.querySelector("button"); if (c) { query.value += c.textContent; query.focus(); } });
      ctrl.append(undo, clear, ins);
      left.append(canvas, ctrl);
      right.append(el("h3", null, "candidats"), cands, el("div", "pos", "Trace les traits dans l'ordre habituel (haut → bas, gauche → droite). Clique un candidat pour sa fiche ; « → saisie » l'ajoute à la recherche."));
      wrap.append(left, right);
      view.append(wrap);
      draw();
      say("手書き : écris un kanji (6 703 modèles de traits KanjiVG).");
    });
  }

  // ---------- exemples ----------
  function examplesHome() {
    show("examples", () => view.append(el("div", "none", "Tape un mot puis Entrée : phrases réelles de Tatoeba qui le contiennent, avec leur traduction.")));
    $("search-label").textContent = "例文"; query.focus();
  }
  async function examples(text, lang) {
    await guard(async () => {
      const r = await call("examples", { text, lang: lang || langSel.value || undefined, limit: 30 });
      show("examples", () => {
        $("search-label").textContent = "例文";
        if (!r.trouve) { view.append(el("div", "none", `Aucune phrase Tatoeba ne contient « ${r.requete} ».`)); return; }
        for (const x of r.exemples) {
          const d = el("div", "ex"), s = el("div", "s", x.phrase);
          s.title = "Clique pour l'écouter";
          s.addEventListener("click", () => { setSpeak(x.phrase, x.langue); speak(); });
          d.append(s);
          if (x.fr) { const t = el("div", "t"); t.append(el("i", null, "fr"), document.createTextNode(x.fr)); d.append(t); }
          if (x.en) { const t = el("div", "t"); t.append(el("i", null, "en"), document.createTextNode(x.en)); d.append(t); }
          view.append(d);
        }
        setSpeak(r.exemples[0].phrase, r.exemples[0].langue);
      });
      say(r.trouve ? `${r.exemples.length} phrase(s) — ${r.source}` : `aucun exemple pour « ${text} »`, !r.trouve);
    });
  }

  // ---------- analyse de phrase ----------
  function analyzeHome() {
    show("analyze", () => {
      const ta = el("textarea", "sentence"); ta.placeholder = "私は昨日りんごを食べました。 / 我喜欢学习中文。 / 저는 학교에 갑니다.";
      ta.value = query.value;
      const go = el("button", "btn main", "解析 analyser");
      go.addEventListener("click", () => analyze(ta.value));
      ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); analyze(ta.value); } });
      view.append(ta, go);
      ta.focus();
    });
    $("search-label").textContent = "成句";
  }
  async function analyze(sentence) {
    sentence = (sentence || "").trim();
    if (!sentence) return;
    await guard(async () => {
      say("Analyse…");
      const r = await call("analyze", { sentence, lang: langSel.value || undefined });
      show("analyze", () => renderAnalysis(r), state.view !== "analyze");
      setSpeak(r.phrase, r.langue);
      say(`${LANG_NAMES[r.langue]} — découpage : ${r.decoupage}${r.absents.length ? ` — absents : ${r.absents.join(", ")}` : ""}`, r.absents.length > 0);
    });
  }
  function renderAnalysis(r) {
    const ta = el("textarea", "sentence"); ta.value = r.phrase;
    ta.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); analyze(ta.value); } });
    const toks = el("div", "tokens");
    const table = el("table", "an"), head = el("tr");
    ["mot", "forme de base", "lecture", "sens (dictionnaire)", "source"].forEach((t) => head.append(el("th", null, t)));
    table.append(head);
    for (const m of r.mots) {
      const gram = !("entree" in m);
      const miss = !gram && !m.entree;
      const t = el("div", `tok${gram ? " gram" : ""}${miss ? " miss" : ""}`, m.mot);
      t.append(el("small", null, m.lecture || ""));
      toks.append(t);
      if (gram) continue;
      const tr = el("tr");
      const w = el("td"); const link = el("button", "chip", m.mot); link.addEventListener("click", () => search(m.forme_de_base || m.mot)); w.append(link);
      tr.append(w, el("td", null, m.forme_de_base || ""), el("td", null, m.lecture || (m.entree && m.entree.lecture) || ""));
      tr.append(el("td", null, m.entree ? m.entree.sens.join(" ; ") : "— absent : sens inconnu, ne pas deviner"), el("td", "pos", m.entree ? m.entree.source : ""));
      table.append(tr);
    }
    view.append(ta, toks, table);
  }

  // ---------- historique ----------
  function historyView() {
    show("history", () => {
      if (!history.length) { view.append(el("div", "none", "Aucun mot cherché pour l'instant.")); return; }
      const chips = el("div", "chips");
      for (const h of history) { const b = el("button", "chip", h); b.addEventListener("click", () => { query.value = h; search(h); }); chips.append(b); }
      const clear = el("button", "btn", "vider l'historique");
      clear.addEventListener("click", () => { history.length = 0; localStorage.removeItem("dict_lab.history"); historyView(); });
      view.append(el("h3", null, "履歴"), chips, clear);
    });
    say(`${history.length} mot(s) dans l'historique (gardé dans ce navigateur seulement).`);
  }

  // ---------- son (voix installées sur ce PC uniquement) ----------
  // 1) le Hub prononce avec une voix Windows ou Piper (marche même sans synthèse vocale dans la fenêtre) ;
  // 2) sinon, voix locale du navigateur. Jamais de voix en ligne.
  function localVoice(lang) {
    if (!("speechSynthesis" in window)) return null;
    return speechSynthesis.getVoices().find((v) => v.localService && v.lang.toLowerCase().startsWith(SPEECH[lang] || "--")) || null;
  }
  // Web Audio : le WAV est décodé en mémoire (la CSP du Hub n'autorise pas de média data: ni blob:).
  let audioCtx = null, playing = null;
  async function playWav(b64) {
    audioCtx = audioCtx || new AudioContext();
    if (audioCtx.state === "suspended") await audioCtx.resume();
    const bytes = Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
    const buffer = await audioCtx.decodeAudioData(bytes.buffer);
    if (playing) { try { playing.stop(); } catch { /* déjà fini */ } }
    playing = audioCtx.createBufferSource();
    playing.buffer = buffer; playing.connect(audioCtx.destination); playing.start();
    return buffer.duration;
  }
  async function speak() {
    const text = state.speakText, lang = state.speakLang;
    if (!text) { say("Rien à prononcer : cherche d'abord un mot."); return; }
    if (!lang) { say("Choisis la langue pour la prononciation.", true); return; }
    let hub = null;
    try { hub = await call("parler", { text, lang, rate: 0.9 }); } catch (e) { hub = { erreur: e.message }; }
    if (hub && hub.audio) {
      try {
        await playWav(hub.audio);
        say(`♪ ${text} — ${hub.voix} (${hub.moteur === "piper" ? "Piper" : "voix de Windows"})`);
      } catch (e) { say(`Lecture du son impossible : ${e.message}`, true); }
      return;
    }
    const voice = localVoice(lang);
    if (voice) {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.voice = voice; u.lang = voice.lang; u.rate = 0.9;
      speechSynthesis.speak(u);
      say(`♪ ${text} — ${voice.name}`);
      return;
    }
    say(hub && hub.message ? hub.message : `Aucune voix ${LANG_NAMES[lang]} disponible${hub && hub.erreur ? ` (${hub.erreur})` : ""}. Rien n'est envoyé en ligne.`, true);
  }
  if ("speechSynthesis" in window) speechSynthesis.addEventListener?.("voiceschanged", () => {});

  // ---------- menu : installation, sources, voix ----------
  async function menu() {
    await guard(async () => {
      const [st, src, vx] = await Promise.all([call("status"), call("sources"), call("voix").catch(() => null)]);
      show("menu", () => renderMenu(st, src, vx));
    });
  }
  let poll = null;
  function renderMenu(st, src, vx) {
    const sec1 = el("div", "menu-sec");
    sec1.append(el("h3", null, "dictionnaires"));
    if (st.installe) {
      const e = st.entrees || {};
      sec1.append(el("div", null, `Base construite le ${st.construit} : ${Object.entries(e).map(([k, v]) => `${LANG_NAMES[k]} ${v.toLocaleString("fr-FR")}`).join(" · ")} ; ${st.kanji} kanji, ${st.traits} tracés, ${st.exemples.toLocaleString("fr-FR")} phrases.`));
    } else {
      sec1.append(el("div", null, "Dictionnaires pas encore installés : environ 580 Mo à télécharger depuis les sites des sources ci-dessous, puis une minute de construction."));
    }
    const inst = el("button", "btn main", st.installe ? "Mettre à jour / reconstruire" : "Installer les dictionnaires");
    const log = el("div", "log");
    inst.addEventListener("click", () => guard(async () => { await call("install"); watch(log); }));
    sec1.append(inst);
    if (st.installation && (st.installation.en_cours || st.installation.journal.length)) { log.textContent = st.installation.journal.join("\n"); sec1.append(log); if (st.installation.en_cours) watch(log); }
    const sec2 = el("div", "menu-sec");
    sec2.append(el("h3", null, "voix locales (bouton Son)"));
    const vs = ("speechSynthesis" in window) ? speechSynthesis.getVoices().filter((v) => v.localService) : [];
    const tbl = el("table");
    for (const l of Object.keys(LANG_NAMES)) {
      const h = vx && vx.par_langue ? vx.par_langue[l] : null;
      const v = vs.find((x) => x.lang.toLowerCase().startsWith(l));
      const name = h ? `${h.nom} (${h.moteur === "piper" ? "Piper" : "Windows"})` : v ? `${v.name} (navigateur)` : "aucune voix installée";
      const tr = el("tr"); tr.append(el("td", null, LANG_NAMES[l]), el("td", null, name));
      tbl.append(tr);
    }
    sec2.append(tbl);
    if (vx && vx.aide && Object.values(vx.par_langue || {}).some((x) => !x)) sec2.append(el("div", null, `Pour ajouter une voix : ${vx.aide}`));
    const sec3 = el("div", "menu-sec");
    sec3.append(el("h3", null, "sources et licences"));
    const t3 = el("table");
    const seen = new Set();
    for (const s of src) {
      if (seen.has(s.credit + s.licence)) continue;
      seen.add(s.credit + s.licence);
      const tr = el("tr"); tr.append(el("td", null, s.credit), el("td", null, s.licence)); t3.append(tr);
    }
    sec3.append(t3, el("div", "pos", "Données téléchargées sur ce PC (data/dict_lab), jamais redistribuées par le dépôt. Découpage : SudachiPy, jieba, Kiwi, PyThaiNLP."));
    view.append(sec1, sec2, sec3);
  }
  function watch(log) {
    if (poll) clearInterval(poll);
    if (!log.isConnected) view.append(log);
    poll = setInterval(async () => {
      try {
        const st = await call("status");
        log.textContent = st.installation.journal.join("\n");
        log.scrollTop = log.scrollHeight;
        if (!st.installation.en_cours) { clearInterval(poll); poll = null; say(st.installation.erreur ? `Installation : ${st.installation.erreur}` : "Dictionnaires prêts.", !!st.installation.erreur); }
      } catch (e) { clearInterval(poll); poll = null; say(e.message, true); }
    }, 1500);
  }

  // ---------- clavier ----------
  const ROWS = [
    ["1", "2", "3", "4", "5", "6", "7", "8", "9", "0", "-"],
    ["q", "w", "e", "r", "t", "y", "u", "i", "o", "p", "'"],
    ["a", "s", "d", "f", "g", "h", "j", "k", "l", "⌫"],
    ["z", "x", "c", "v", "b", "n", "m", "空白", "訳/決定"],
  ];
  const KANA_HINT = { a: "あ", i: "い", u: "う", e: "え", o: "お" };
  for (const row of ROWS) {
    const r = el("div", "krow");
    for (const k of row) {
      const b = el("button", k === "訳/決定" ? "enter wide" : k === "空白" ? "space" : k === "⌫" ? "wide" : null, k === "空白" ? "" : k);
      if (k === "空白") b.append(el("small", null, "espace"));
      if (KANA_HINT[k]) b.append(el("small", null, KANA_HINT[k]));
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.addEventListener("click", () => key(k));
      r.append(b);
    }
    $("keyboard").append(r);
  }
  function key(k) {
    const target = document.activeElement && document.activeElement.tagName === "TEXTAREA" ? document.activeElement : query;
    if (k === "訳/決定") { if (target !== query) analyze(target.value); else submit(); return; }
    if (k === "⌫") target.value = target.value.slice(0, -1);
    else target.value += k === "空白" ? " " : k;
    target.dispatchEvent(new Event("input"));
    target.focus();
  }

  // ---------- touches ----------
  document.querySelectorAll("#tabs button[data-input]").forEach((b) => b.addEventListener("click", () => { setInput(b.dataset.input); if (state.view === "examples" || state.view === "analyze") home(); query.focus(); }));
  document.querySelectorAll("#tabs button[data-view]").forEach((b) => b.addEventListener("click", () => (b.dataset.view === "examples" ? (query.value.trim() ? examples(currentText()) : examplesHome()) : analyzeHome())));
  document.querySelectorAll(".func-row button").forEach((b) => b.addEventListener("click", () => {
    const fn = b.dataset.fn;
    if (fn === "kanji") { const c = [...query.value.trim()][0]; return c && /[㐀-鿿豈-﫿]/.test(c) ? kanji(c) : kanjiHome(); }
    if (fn === "radicals") return radicals();
    if (fn === "hand") return hand();
    if (fn === "examples") return query.value.trim() ? examples(currentText()) : examplesHome();
    if (fn === "analyze") return analyzeHome();
    if (fn === "furigana") return furiganaHome();
    if (fn === "cards") return cardsHome();
    if (fn === "mode") return setInput(state.input === "kana" ? "abc" : "kana");
  }));
  $("k-home").addEventListener("click", () => home());
  $("k-history").addEventListener("click", historyView);
  $("k-sound").addEventListener("click", speak);
  $("k-back").addEventListener("click", back);
  $("k-menu").addEventListener("click", menu);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") back(); });

  // ---------- démarrage ----------
  home(false);
  call("status").then((st) => {
    if (!st.installe) { say("Dictionnaires pas encore installés : touche Menu › Installer les dictionnaires.", true); }
    else say(`Prêt — ${Object.values(st.entrees || {}).reduce((a, b) => a + b, 0).toLocaleString("fr-FR")} entrées, ${st.kanji} kanji, ${st.exemples.toLocaleString("fr-FR")} phrases.`);
  }).catch((e) => say(e.message, true));
  query.focus();
})();
