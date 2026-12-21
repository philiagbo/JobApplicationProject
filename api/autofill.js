// Page-side half of the autofill worker. autofill.py replaces the placeholder with a per-process name before
// installing this as an init script. It only reads and marks the page: it never clicks, submits or navigates.
(function () {
  const TEXT_TYPES = ["text", "email", "tel", "url", "search", "number"];
  const SKIP_TYPES = ["hidden", "submit", "button", "image", "reset", "password"];
  const WIDGET_TYPES = ["date", "time", "datetime-local", "month", "week", "color", "range"];
  const WIDGET_SEL = "[role=combobox], [role=listbox], [contenteditable]";
  const SELECTOR = "input, textarea, select, " + WIDGET_SEL;

  // the binding is captured and its global removed before page scripts run, so they cannot call it to read the person's answers
  const nativeCall = window["__JH__"];
  try { delete window["__JH__"]; } catch (e) {}

  const clean = (s) => (s || "").replace(/\s+/g, " ").trim().slice(0, 500);

  function editable(el) {
    return el.hasAttribute("contenteditable") && el.getAttribute("contenteditable") !== "false";
  }

  // the one place that decides what the worker handles; scan() and sig() both go through it
  function kindOf(el) {
    if (el.parentElement && el.parentElement.closest(WIDGET_SEL)) return null; // inside a widget: the widget is the field
    const t = el.tagName === "INPUT" ? (el.getAttribute("type") || "text").toLowerCase() : "";
    if (t === "password") return null; // never tagged, filled or read (T-05-07)
    if (editable(el) || ["combobox", "listbox"].indexOf(el.getAttribute("role")) !== -1) return "widget";
    if (el.tagName === "TEXTAREA") return "textarea";
    if (el.tagName === "SELECT") return el.multiple ? "widget" : "select";
    if (el.tagName !== "INPUT" || SKIP_TYPES.indexOf(t) !== -1) return null;
    if (WIDGET_TYPES.indexOf(t) !== -1 || ["", "false"].indexOf(el.getAttribute("aria-haspopup") || "") === -1) return "widget";
    return { file: "file", radio: "radio", checkbox: "checkbox" }[t] || (TEXT_TYPES.indexOf(t) !== -1 ? "text" : null);
  }

  const shown = (el) => !!el && el.getClientRects().length > 0;

  // What the person sees of a field: the field itself or, for a file input hidden behind a styled button or drop zone, its visible
  // label or the box around it. null when nothing of it is visible, such as a field in a later step of the form.
  // ponytail: a hidden input inside its own hidden wrapper with no label is still missed; per-site code would be needed
  function faceOf(el) {
    if (shown(el)) return el;
    if (kindOf(el) !== "file") return null;
    return Array.prototype.find.call(el.labels || [], shown) || (shown(el.parentElement) ? el.parentElement : null);
  }

  function eligible(el) {
    return !!kindOf(el) && !el.disabled && !el.readOnly && !!faceOf(el);
  }

  function isEmpty(el) {
    if (el.tagName === "SELECT") {
      return el.multiple ? !Array.prototype.some.call(el.options, (o) => o.selected && o.value !== "") : el.value === "" || el.selectedIndex < 0;
    }
    if (el.tagName === "INPUT" || el.tagName === "TEXTAREA") {
      if (el.type === "radio" || el.type === "checkbox") return !el.checked;
      if (el.type === "file") return el.files.length === 0;
      return el.value.trim() === "";
    }
    if (editable(el)) return el.textContent.trim() === "";
    // ponytail: a required div combobox keeps the job needs_input even after the person picks a value; the site's own
    // Submit and Mark as applied still work (D-12 ceiling)
    return true;
  }

  // one entry per field the person sees: radios sharing a name are one group, so are checkboxes sharing a name
  function items() {
    const out = [];
    Array.prototype.filter.call(document.querySelectorAll(SELECTOR), eligible).forEach((el) => {
      const kind = kindOf(el);
      const g = (kind === "radio" || kind === "checkbox") && el.name
        ? out.find((o) => o.kind === kind && o.els[0].name === el.name && o.els[0].form === el.form) : null;
      if (g) g.els.push(el); else out.push({ kind: kind, els: [el] });
    });
    out.forEach((g) => { if (g.kind === "checkbox" && g.els.length > 1) g.kind = "widget"; });
    return out;
  }

  function labelOf(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    const named = ids.map((id) => { const n = document.getElementById(id); return n ? n.textContent : ""; }).join(" ");
    return clean(named) || clean(el.labels && el.labels[0] && el.labels[0].textContent) || clean(el.getAttribute("aria-label"))
      || clean(el.placeholder) || clean(el.name) || clean(el.id);
  }

  function groupLabelOf(el) {
    const fs = el.closest("fieldset");
    const legend = fs && fs.querySelector("legend");
    if (legend) return clean(legend.textContent);
    const rg = el.closest("[role=radiogroup]");
    return (rg && labelOf(rg)) || clean(el.name);
  }

  function optionLabel(el) {
    return clean(el.labels && el.labels[0] && el.labels[0].textContent) || clean(el.getAttribute("aria-label")) || clean(el.value);
  }

  // option texts of a select; a first option with no value is the "Select..." prompt
  function optionsOf(g) {
    const el = g.els[0];
    if (g.kind === "select") {
      return Array.prototype.filter.call(el.options, (o, i) => !(i === 0 && o.value === "")).map((o) => clean(o.text));
    }
    if (g.kind === "radio") return g.els.map(optionLabel);
    return g.kind === "checkbox" ? ["Yes", "No"] : [];
  }

  // the fields scan() has reported: one the page replaced is gone from the page, so its successor is new to scan() and not "marked"
  const known = new Set();
  let replaced = 0; // how many of them the page has taken out; sig() counts it, so a rebuilt form gets a full pass

  function scan() {
    document.querySelectorAll("[data-jh]").forEach((e) => { e.removeAttribute("data-jh"); e.removeAttribute("data-jh-opt"); });
    return items().map((g, i) => {
      const el = g.els[0];
      const marked = g.els.some((e) => known.has(e));
      g.els.forEach((e, k) => {
        e.setAttribute("data-jh", String(i)); if (g.kind === "radio") e.setAttribute("data-jh-opt", String(k));
        known.add(e);
      });
      const label = g.kind === "radio" ? groupLabelOf(el) : labelOf(el);
      const rg = el.closest("[role=radiogroup]");
      return {
        i: i, kind: g.kind, label: label, options: optionsOf(g),
        required: g.els.some((e) => e.required || e.getAttribute("aria-required") === "true")
          || !!(g.kind === "radio" && rg && rg.getAttribute("aria-required") === "true") || /\*|\(required\)/i.test(label),
        empty: g.els.every(isEmpty), hidden: !shown(el), marked: marked,
        name: g.kind === "file" ? el.name + " " + el.id : el.name || "", // a styled upload is often labelled only "Attach": its id says CV
        autocomplete: el.getAttribute("autocomplete") || "",
        type: (el.getAttribute("type") || "").toLowerCase(),
      };
    });
  }

  const OUTLINE = { red: "3px solid #d93025", amber: "3px solid #f29900" };

  function mark(spec) {
    spec.forEach((s) => {
      document.querySelectorAll('[data-jh="' + Number(s.i) + '"]').forEach((el) => {
        const face = faceOf(el) || el;
        // outline = what the person sees; jhState = what the app did (changed only when state is not null)
        if (s.color === "settle") {
          if (el.dataset.jhOutline === "red") { face.style.outline = ""; el.dataset.jhOutline = ""; }
        } else {
          face.style.outline = OUTLINE[s.color] || "";
          el.dataset.jhOutline = s.color || "";
        }
        face.style.outlineOffset = "2px";
        if (s.state !== null && s.state !== undefined) {
          el.dataset.jhState = s.state;
          if (s.state === "amber") el.dataset.jhFilled = s.filled;
        }
      });
    });
  }

  // [structure, empties]: a new page, new fields or a form the page rebuilt change the first; the person filling or clearing a field changes the second
  function sig() {
    const its = items();
    const pw = hasPassword();
    known.forEach((e) => { if (!e.isConnected) { known.delete(e); replaced++; } }); // a form the page threw away and built again has the same names
    const structure = location.pathname + "|" + its.length + "|" + its.map((g) => g.els[0].name || g.els[0].id).join(",") + "|" + pw + "|" + replaced;
    return [structure, its.map((g) => (g.els.every(isEmpty) ? "1" : "0")).join("")];
  }

  // facts about possible Apply controls; autofill.py decides which one (if any) to click
  function applyCandidates() {
    document.querySelectorAll("[data-jh-apply]").forEach((e) => e.removeAttribute("data-jh-apply"));
    const out = [];
    const els = document.querySelectorAll("a[href], button, input[type=submit], input[type=button], [role=button]");
    for (let n = 0; n < els.length && out.length < 200; n++) {
      const el = els[n];
      if (el.getClientRects().length === 0) continue;
      const text = ((el.tagName === "INPUT" ? el.value : el.innerText) || "").replace(/\s+/g, " ").trim();
      if (!text || text.length > 60) continue;
      const href = el.tagName === "A" ? el.getAttribute("href") || "" : "";
      el.setAttribute("data-jh-apply", String(out.length));
      out.push({ k: out.length, text: text, type: (el.getAttribute("type") || "").toLowerCase(),
        owned: !!(el.form || el.closest("form")), frag: href.charAt(0) === "#" ? href : "" });
    }
    return out;
  }

  function hasPassword() {
    return Array.prototype.some.call(document.querySelectorAll('input[type="password"]'), (e) => e.getClientRects().length > 0);
  }

  // --- reports to autofill.py through the context-wide binding. The page decides nothing: Python judges the words (D-20) ---

  // resolves null on an untracked page, or when anything goes wrong
  function call(op, payload, text) {
    const fn = nativeCall;
    if (typeof fn !== "function") return Promise.resolve(null);
    try {
      return Promise.resolve(fn(op, payload === undefined ? null : payload, text || "")).catch(() => null);
    } catch (e) {
      return Promise.resolve(null);
    }
  }

  function textOf(el) {
    return ((el.tagName === "INPUT" ? el.value : el.innerText) || "").replace(/\s+/g, " ").trim().slice(0, 500);
  }

  // the item for one outlined field; files, checkboxes, passwords and widgets never produce one
  function one(el) {
    const kind = kindOf(el);
    const state = el.dataset && el.dataset.jhState;
    if (["text", "textarea", "select", "radio"].indexOf(kind) === -1 || (state !== "red" && state !== "amber")) return null;
    let label, value;
    if (kind === "radio") {
      label = groupLabelOf(el);
      const group = el.dataset.jh === undefined ? [el] : Array.prototype.slice.call(document.querySelectorAll('input[data-jh="' + el.dataset.jh + '"]'));
      const on = group.filter((r) => r.checked)[0];
      value = on ? optionLabel(on) : "";
    } else {
      label = labelOf(el);
      value = kind === "select" ? (el.selectedIndex >= 0 && el.value !== "" ? clean(el.options[el.selectedIndex].text) : "") : el.value;
    }
    return { label: label, value: value, state: state, filled: el.dataset.jhFilled || "", kind: kind };
  }

  // every red or amber field of this frame, a radio group once
  function collect() {
    const seen = {};
    const out = [];
    document.querySelectorAll("[data-jh-state]").forEach((el) => {
      if (el.type === "radio" && el.dataset.jh !== undefined) {
        if (seen[el.dataset.jh]) return;
        seen[el.dataset.jh] = true;
      }
      const it = one(el);
      if (it) out.push(it);
    });
    return out.slice(0, 100);
  }

  // fires only after native validation passed; event.submitter's text is what Python judges
  document.addEventListener("submit", (e) => {
    if (e.isTrusted) call("submit", collect(), e.submitter ? textOf(e.submitter) : "");
  }, true);

  document.addEventListener("change", (e) => {
    if (!e.isTrusted || !e.target || !e.target.closest) return;
    const el = e.target.closest("[data-jh-state]");
    const it = el && one(el);
    if (it) call("typed", it);
  }, true);

  // A trusted click on a script-only submit button (outside any form, not a link) in a frame with at least two filled-in fields.
  // Native submits are seen by the submit listener after validation. Python judges the control's text.
  // ponytail: a submit whose control has no readable text, or one worded outside Python's list, is missed; the bar's Mark as applied covers it
  document.addEventListener("click", (e) => {
    if (!e.isTrusted || !e.target || !e.target.closest) return;
    const el = e.target.closest("button, input[type=submit], input[type=button], [role=button]");
    if (!el || el.form || el.closest("form") || el.closest("a[href]")) return;
    const filled = Array.prototype.filter.call(document.querySelectorAll("[data-jh]"), (f) => !isEmpty(f));
    if (filled.length >= 2) call("click", collect(), textOf(el));
  }, true);

  // --- the in-tab bar (D-21, D-25): top frame only, in a closed shadow root, text only through textContent. It never types into,
  // clicks, submits or changes a site control; collect() only reads. The binding answers null for a page the app does not track, so
  // the poll keeps running: a popup is adopted a few seconds after it loads, and a finished job's tab loses its bar. ---
  if (window.top === window) {
    const BAR_CSS = ":host{all:initial;position:fixed;bottom:12px;right:12px;z-index:2147483647}"
      + ".bar{font:13px/1.4 system-ui,sans-serif;color:#202124;background:#fff;border:1px solid #dadce0;border-radius:8px;"
      + "box-shadow:0 2px 8px rgba(0,0,0,.25);padding:8px 10px;max-width:340px}"
      + ".t{font-weight:600}.s{margin:2px 0 6px}.m{margin:4px 0 0;font-size:12px}"
      + "button{font:inherit;margin-right:6px;padding:3px 8px;border:1px solid #1a73e8;border-radius:4px;background:#fff;color:#1a73e8;cursor:pointer}"
      + ".p{margin-top:6px;max-height:50vh;overflow:auto}.r{border-top:1px solid #dadce0;padding:4px 0}.l{font-weight:600;font-size:12px}"
      + ".v{white-space:pre-wrap;word-break:break-word;margin:2px 0}";
    let host = null;
    let title, status, msg, toggle, panel, ask;
    let busy = false;
    let loaded = false;

    function line(box, text) {
      const d = document.createElement("div");
      d.textContent = text;
      box.appendChild(d);
    }

    function show(lines) {
      msg.textContent = "";
      lines.forEach((t) => line(msg, t));
    }

    function button(label, onclick) {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = label;
      b.addEventListener("click", onclick);
      return b;
    }

    // ponytail: the clipboard needs a secure context and a click, and all five boards are https; a plain-http page shows "Copy failed"
    function copyRow(label, value) {
      const r = document.createElement("div");
      r.className = "r";
      line(r, label);
      r.firstChild.className = "l";
      line(r, value);
      r.lastChild.className = "v";
      const b = button("Copy", () => {
        Promise.resolve().then(() => navigator.clipboard.writeText(value)).then(
          () => { b.textContent = "Copied"; }, () => { b.textContent = "Copy failed"; });
      });
      r.appendChild(b);
      panel.appendChild(r);
    }

    function fillPanel(p) {
      panel.textContent = "";
      if (!p || typeof p !== "object") return line(panel, "Could not load your answers");
      [].concat(p.profile || [], p.answers || []).forEach((kv) => copyRow(String(kv[0]), String(kv[1])));
      if (p.cover) copyRow("Cover letter", String(p.cover));
    }

    function build() {
      host = document.createElement("div");
      host.setAttribute("data-jh-bar", "");
      const root = host.attachShadow({ mode: "closed" });
      const sheet = new CSSStyleSheet();
      sheet.replaceSync(BAR_CSS);
      root.adoptedStyleSheets = [sheet];
      const bar = document.createElement("div");
      bar.className = "bar";
      title = document.createElement("div");
      title.className = "t";
      status = document.createElement("div");
      status.className = "s";
      msg = document.createElement("div");
      msg.className = "m";
      const row = document.createElement("div");
      row.appendChild(button("Save my answers", () => {
        call("save", collect()).then((r) => {
          if (!r || typeof r.saved !== "number") return show(["Could not save your answers"]);
          show(["Saved " + r.saved + " answers"].concat((r.skipped || []).map(
            (k) => "Not saved: " + k.question + " (" + String(k.reason).replace(/^Not saved: /, "") + ")")));
        });
      }));
      row.appendChild(button("Mark as applied", () => {
        call("applied", collect()).then((r) => show([r && r.ok ? "Marked as applied" : "Could not mark as applied"]));
      }));
      row.appendChild(button("Skip job", () => { show([]); ask.hidden = false; }));
      ask = document.createElement("div");
      ask.className = "m";
      ask.hidden = true;
      line(ask, "Skip this job? This tab will close, and anything you typed here will be lost.");
      ask.appendChild(button("Yes, skip it", () => {
        ask.hidden = true;
        call("skip").then((r) => show([r && r.ok ? "Skipped. This tab will close." : "Could not skip this job"]));
      }));
      ask.appendChild(button("Not yet", () => { ask.hidden = true; }));
      toggle = button("Show answers", () => {
        panel.hidden = !panel.hidden;
        toggle.textContent = panel.hidden ? "Show answers" : "Hide answers";
        if (!loaded) { loaded = true; call("panel").then(fillPanel); }
      });
      toggle.hidden = true;
      row.appendChild(toggle);
      panel = document.createElement("div");
      panel.className = "p";
      panel.hidden = true;
      [title, status, row, ask, msg, panel].forEach((n) => bar.appendChild(n));
      root.appendChild(bar);
    }

    function render(st) {
      if (!host) build();
      if (!host.isConnected) document.documentElement.appendChild(host);
      title.textContent = String(st.title || "");
      toggle.hidden = !st.board;
      const r = String(st.reason || "");
      status.textContent = st.status === "ready" ? "Ready to submit: review, then click the site's Submit"
        : st.status === "needs_input" ? "Needs your input: " + r
        : st.status === "filling" ? "Filling..." : st.status === "applied" ? "Applied" : String(st.status || "");
    }

    function poll() {
      if (busy) return;
      busy = true;
      call("state").then((st) => {
        busy = false;
        if (st && typeof st === "object") render(st);
        else if (host) { host.remove(); host = null; }
      });
    }

    function startBar() {
      poll();
      setInterval(poll, 2000);
    }

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", startBar);
    else startBar();
  }

  window["__JH__" + "_fn"] = { scan: scan, mark: mark, sig: sig, applyCandidates: applyCandidates, hasPassword: hasPassword };
})();
