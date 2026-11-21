// Page-side half of the autofill worker. autofill.py replaces the placeholder with a per-process name before
// installing this as an init script. It only reads and marks the page: it never clicks, submits or navigates.
(function () {
  const TEXT_TYPES = ["text", "email", "tel", "url", "search", "number"];
  const SKIP_TYPES = ["hidden", "submit", "button", "image", "reset", "password"];

  const clean = (s) => (s || "").replace(/\s+/g, " ").trim().slice(0, 500);

  // the one place that decides what the worker handles; scan() and sig() both go through it
  function kindOf(el) {
    if (el.tagName === "TEXTAREA") return "textarea";
    if (el.tagName === "SELECT") return el.multiple ? null : "select"; // ponytail: radio, checkbox and widgets are added by task 3
    if (el.tagName !== "INPUT") return null;
    const t = (el.getAttribute("type") || "text").toLowerCase();
    if (t === "file") return "file";
    return SKIP_TYPES.indexOf(t) === -1 && TEXT_TYPES.indexOf(t) !== -1 ? "text" : null;
  }

  function eligible(el) {
    return !!kindOf(el) && !el.disabled && !el.readOnly && el.getClientRects().length > 0;
  }

  function isEmpty(el) {
    if (el.tagName === "SELECT") return el.value === "" || el.selectedIndex < 0;
    if (el.type === "file") return el.files.length === 0;
    return el.value.trim() === "";
  }

  function fields() {
    return Array.prototype.filter.call(document.querySelectorAll("input, textarea, select"), eligible);
  }

  function labelOf(el) {
    const ids = (el.getAttribute("aria-labelledby") || "").split(/\s+/).filter(Boolean);
    const named = ids.map((id) => { const n = document.getElementById(id); return n ? n.textContent : ""; }).join(" ");
    return clean(named) || clean(el.labels && el.labels[0] && el.labels[0].textContent) || clean(el.getAttribute("aria-label"))
      || clean(el.placeholder) || clean(el.name) || clean(el.id);
  }

  // option texts of a select; a first option with no value is the "Select..." prompt
  function optionsOf(el) {
    if (el.tagName !== "SELECT") return [];
    return Array.prototype.filter.call(el.options, (o, i) => !(i === 0 && o.value === "")).map((o) => clean(o.text));
  }

  function scan() {
    document.querySelectorAll("[data-jh]").forEach((e) => e.removeAttribute("data-jh"));
    return fields().map((el, i) => {
      el.setAttribute("data-jh", String(i));
      const label = labelOf(el);
      return {
        i: i, kind: kindOf(el), label: label, options: optionsOf(el),
        required: el.required || el.getAttribute("aria-required") === "true" || /\*|\(required\)/i.test(label),
        empty: isEmpty(el), name: el.name || "", autocomplete: el.getAttribute("autocomplete") || "",
        type: (el.getAttribute("type") || "").toLowerCase(),
      };
    });
  }

  const OUTLINE = { red: "3px solid #d93025", amber: "3px solid #f29900" };

  function mark(spec) {
    spec.forEach((s) => {
      document.querySelectorAll('[data-jh="' + Number(s.i) + '"]').forEach((el) => {
        // outline = what the person sees; jhState = what the app did (changed only when state is not null)
        if (s.color === "settle") {
          if (el.dataset.jhOutline === "red") { el.style.outline = ""; el.dataset.jhOutline = ""; }
        } else {
          el.style.outline = OUTLINE[s.color] || "";
          el.dataset.jhOutline = s.color || "";
        }
        el.style.outlineOffset = "2px";
        if (s.state !== null && s.state !== undefined) {
          el.dataset.jhState = s.state;
          if (s.state === "amber") el.dataset.jhFilled = s.filled;
        }
      });
    });
  }

  // [structure, empties]: a new page or new fields change the first; the person filling or clearing a field changes the second
  function sig() {
    const els = fields();
    const pw = Array.prototype.some.call(document.querySelectorAll('input[type="password"]'), (e) => e.getClientRects().length > 0);
    const structure = location.pathname + "|" + els.length + "|" + els.map((e) => e.name || e.id).join(",") + "|" + pw;
    return [structure, els.map((e) => (isEmpty(e) ? "1" : "0")).join("")];
  }

  window["__JH__" + "_fn"] = { scan: scan, mark: mark, sig: sig };
})();
