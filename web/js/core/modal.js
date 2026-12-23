/* Modale commune (mail, dépôt, confirmations) : Échap, clic sur le fond, piège du focus, retour du focus.
   Une seule modale à la fois, sauf une confirmation par-dessus : on retrouve ensuite la première.
   onEscape / onBackdrop reçoivent close() et décident (le dépôt refuse de se fermer pendant un envoi, et Échap revient
   en arrière depuis l'écran rouge). */
import { esc } from "./dom.js";

let current = null;

const FOCUSABLES = 'button:not([disabled]), a[href], input:not([disabled]), [tabindex="0"]';

// Piège du focus : Tab et Maj+Tab bouclent dans `box` (modale ou bulle). À appeler depuis le keydown quand e.key === "Tab".
export function trapFocus(e, box) {
  const f = [...box.querySelectorAll(FOCUSABLES)].filter((el) => el.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1], a = document.activeElement;
  if (a === box || !box.contains(a)) { e.preventDefault(); (e.shiftKey ? last : first).focus(); }
  else if (e.shiftKey && a === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && a === last) { e.preventDefault(); first.focus(); }
}

export const modalOpen = () => current !== null;
export const closeModal = () => { if (current) current.close(); };

export function openModal({ id = "", className = "", labelledBy = "", html = "", onEscape, onBackdrop, onClose, opener = document.activeElement } = {}) {
  const back = document.createElement("div");
  back.className = "modal-back";
  if (id) back.id = id;
  back.innerHTML = `<div class="modal${className ? ` ${className}` : ""}" role="dialog" aria-modal="true" aria-labelledby="${esc(labelledBy)}">${html}</div>`;
  document.body.appendChild(back);
  document.body.classList.add("modal-open");
  const box = back.firstElementChild;
  const dessous = current;

  const close = () => {
    if (!back.isConnected) return;
    back.remove();
    document.removeEventListener("keydown", onKey, true);
    if (current && current.back === back) current = dessous && dessous.back.isConnected ? dessous : null;
    if (!current) document.body.classList.remove("modal-open");
    if (opener && opener.focus) opener.focus();
    if (onClose) onClose();
  };
  const onKey = (e) => {
    if (current && current.back !== back) return;     // une confirmation est ouverte par-dessus
    if (e.key === "Escape") {
      e.preventDefault(); e.stopPropagation();
      if (onEscape) onEscape(close); else close();
    } else if (e.key === "Tab") {
      trapFocus(e, box);
    }
  };
  document.addEventListener("keydown", onKey, true);
  back.addEventListener("mousedown", (e) => {
    if (e.target !== back) return;
    if (onBackdrop) onBackdrop(close); else close();
  });
  current = { back, box, close };
  return current;
}

// Remplace confirm() : résout true si l'action est confirmée, false sinon (Annuler, Échap, clic sur le fond).
export function confirmModal({ title, text, ok, cancel = "Annuler" }) {
  return new Promise((resolve) => {
    let answer = false;
    const m = openModal({
      className: "confirm",
      labelledBy: "confirm-title",
      html: `<header class="modal-head"><div><h2 id="confirm-title">${esc(title)}</h2></div></header>
        <div class="modal-body">${esc(text)}</div>
        <footer class="modal-foot"><button class="btn" type="button" data-act="cancel">${esc(cancel)}</button>
          <button class="btn danger" type="button" data-act="ok">${esc(ok)}</button></footer>`,
      onClose: () => resolve(answer),
    });
    m.box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-act]");
      if (!b) return;
      answer = b.dataset.act === "ok";
      m.close();
    });
    m.box.querySelector("[data-act=cancel]").focus();
  });
}
