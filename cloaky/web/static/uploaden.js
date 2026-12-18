// Uploaden van een video, of van alle bestanden van een gekozen map (een Sense-export).
import { $ } from "./dom.js";
import { foutTekst, haal, meld, t } from "./api.js";

// Een XMLHttpRequest, want alleen die meldt de voortgang van een upload; de browser leest het
// bestand zelf in stukken van de schijf, ook bij tientallen gigabytes. `voortgang` krijgt de
// bytes van dit bestand die al binnen zijn.
function stuur(url, bestand, voortgang) {
  return new Promise((klaar, mis) => {
    const aanvraag = new XMLHttpRequest();
    aanvraag.open("PUT", url);
    aanvraag.upload.onprogress = (e) => voortgang(e.loaded);
    aanvraag.onload = () => {
      if (aanvraag.status < 300) klaar();
      else mis(new Error(foutTekst(JSON.parse(aanvraag.responseText || "{}"), aanvraag.status)));
    };
    aanvraag.onerror = () => mis(new Error(t("fout_netwerk")));
    aanvraag.send(bestand);
  });
}

const kodeer = (pad) => pad.split("/").map(encodeURIComponent).join("/");

// Eén video: `bestanden` heeft één bestand
export const uploadVideo = (bestand) => upload([bestand], (b) => `/api/invoer/${kodeer(b.name)}`);

// Een map: de server maakt eerst een plek, ontvangt de bestanden en sluit af; gaat er iets mis,
// dan ruimt de server alles op. Geeft de naam van de map terug.
export async function uploadMap(bestanden) {
  const naam = bestanden[0].webkitRelativePath.split("/")[0];
  const url = `/api/invoer-map/${encodeURIComponent(naam)}`;
  await haal(url, { methode: "POST" });
  // De eerste naam in het pad is de mapnaam zelf, en die staat al in de url
  await upload(bestanden, (b) => `${url}/${kodeer(b.webkitRelativePath.split("/").slice(1).join("/"))}`);
  await haal(`${url}/klaar`, { methode: "POST" });
  return naam;
}

// Alle bestanden na elkaar, met één balk over het geheel
async function upload(bestanden, adres) {
  const balk = $("upload");
  const totaal = bestanden.reduce((som, b) => som + b.size, 0) || 1;
  let gedaan = 0;
  try {
    for (const [n, b] of bestanden.entries()) {
      if (bestanden.length > 1) meld(t("map_upload", { gedaan: n + 1, totaal: bestanden.length }));
      await stuur(adres(b), b, (geladen) => {
        balk.hidden = false;
        balk.value = ((gedaan + geladen) / totaal) * 100;
      });
      gedaan += b.size;
    }
  } finally {
    balk.hidden = true;
  }
}
