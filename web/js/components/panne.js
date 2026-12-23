/* Bandeau « Service indisponible, données de 14h32 » : la page garde les dernières données chargées. */
import { boutonReessayer } from "../core/api.js";
import { fDayMonth, hm, sameDay } from "../core/dates.js";
import { esc } from "../core/dom.js";

// `panne` vient de la réponse du serveur : { depuis: date des données (secondes), message }. Sans panne : rien.
export function bandeau(source, panne) {
  if (!panne) return "";
  const d = new Date(panne.depuis * 1000);
  const quand = sameDay(d, new Date(Date.now())) ? `de ${hm(d)}` : `du ${fDayMonth.format(d)} à ${hm(d)}`;
  const quoi = panne.message?.includes("certificat de sécurité refusé") ? "Certificat de sécurité refusé" : "Service indisponible";
  return `<div class="panne" role="status" title="${esc(panne.message)}"><span>${quoi}, données ${quand}</span>${boutonReessayer(source)}</div>`;
}
