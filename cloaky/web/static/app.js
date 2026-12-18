// De pagina: houdt de toestand bij en verbindt beeld, lijsten en server.
import { $, el } from "./dom.js";
import { Beeld } from "./beeld.js";
import { foutTekst, gedeeld, haal, laadTeksten, meld, persoonNaam, t, tijd } from "./api.js";
import { bouwSoorten, toonCameras, toonInvoer, toonMaskers, toonPersonen, toonUitvoer } from "./lijsten.js";
import { volgTaak } from "./taak.js";

const STERKTES = ["FIJN", "NORMAAL", "STERK", "ZWART"];
const MODI = ["persoon", "gezicht", "geen"];

let video = null;
let frame = 0;
let afspelen = false;
let invoer = [];

const beeld = new Beeld({
  opKlik: (id) => kiesPersoon(id),
  opGetekend: (vorm, punten) => nieuwMasker(vorm, punten),
});
const startTaak = volgTaak((taak) => taakKlaar(taak));

// Voert een actie uit en toont een eventuele fout in de melding
const veilig = (actie) => async (...args) => {
  try {
    await actie(...args);
  } catch (fout) {
    meld(fout.message, true);
  }
};

// --- video openen en tonen ---------------------------------------------------------------------

async function toonVideo(info) {
  video = info;
  beeld.zetVideo(info);
  $("schuif").max = Math.max(0, info.aantal - 1);
  $("schuif").disabled = false;
  vulInstellingen();
  vernieuwLijsten();
  await spring(Math.min(frame, info.aantal - 1));
}

// Een andere camera van de export: eigen beeld, analyse en keuzes; de plek in de tijd blijft
const kiesCamera = veilig(async (nummer) => {
  stopAfspelen();
  beeld.gekozen = null;
  await toonVideo(await haal("/api/video/camera", { methode: "PUT", body: { camera: nummer } }));
});

async function open(naam) {
  stopAfspelen();
  frame = 0;
  beeld.gekozen = null;
  await toonVideo(await haal("/api/video", { methode: "POST", body: { naam } }));
  vernieuwInvoer();
}

async function spring(nummer) {
  frame = Math.max(0, Math.min(nummer, video.aantal - 1));
  $("schuif").value = frame;
  $("tijd").textContent = `${tijd(frame / video.fps)} / ${tijd(video.aantal / video.fps)}`;
  return beeld.toon(frame, $("voorbeeld").checked);
}

async function speel() {
  afspelen = true;
  $("afspelen").textContent = t("pauzeer");
  let vorige = performance.now();
  while (afspelen && frame < video.aantal - 1) {
    // Loopt het beeld achter, dan slaan we frames over in plaats van trager af te spelen
    const nu = performance.now();
    const stap = Math.max(1, Math.round(((nu - vorige) * video.fps) / 1000));
    vorige = nu;
    await spring(frame + stap).catch((f) => (stopAfspelen(), meld(f.message, true)));
  }
  stopAfspelen();
}

function stopAfspelen() {
  afspelen = false;
  $("afspelen").textContent = t("afspelen");
}

// --- instellingen en keuzes --------------------------------------------------------------------

function vulInstellingen() {
  $("standaard").value = video.standaard;
  $("sterkte").value = video.sterkte;
  $("omkeren").checked = video.achtergrond;
  bouwSoorten(video.soorten, () => wijzig({ soorten: gekozenSoorten() }));
}

const gekozenSoorten = () => [...document.querySelectorAll("#soorten input:checked")].map((v) => v.value);

// Stuurt een wijziging naar de server en toont wat die er (gecontroleerd) van maakt
const wijzig = veilig(async (wijziging) => {
  video = await haal("/api/video/keuze", { methode: "PATCH", body: wijziging });
  beeld.zetVideo(video);
  vernieuwLijsten();
  await beeld.opnieuw($("voorbeeld").checked);
});

const algemeneKeuze = () => ({ standaard: $("standaard").value, sterkte: $("sterkte").value, achtergrond: $("omkeren").checked });

function kiesPersoon(id) {
  beeld.gekozen = beeld.gekozen === id ? null : id;
  vernieuwLijsten();
  beeld.opnieuw($("voorbeeld").checked);
}

// --- maskers -----------------------------------------------------------------------------------

const stuurMaskers = veilig(async (maskers) => {
  video = await haal("/api/video/maskers", { methode: "PUT", body: maskers });
  beeld.zetVideo(video);
  vernieuwLijsten();
  await beeld.opnieuw($("voorbeeld").checked);
});

function nieuwMasker(vorm, punten) {
  stuurMaskers([...video.maskers, { vorm, sleutels: { [frame]: punten }, van: frame, tot: video.aantal - 1, blurren: true, naam: "" }]);
}

const wijzigMasker = (n, velden) => stuurMaskers(video.maskers.map((m, i) => (i === n ? { ...m, ...velden } : m)));

function kiesTekenvorm(vorm) {
  const nieuw = beeld.tekenvorm === vorm ? null : vorm;
  beeld.zetTekenvorm(nieuw);
  $("rechthoek").classList.toggle("actief", nieuw === "rechthoek");
  $("ellips").classList.toggle("actief", nieuw === "ellips");
}

// --- lijsten -----------------------------------------------------------------------------------

function vernieuwLijsten() {
  toonCameras(video, kiesCamera);
  toonPersonen(video, beeld.gekozen, {
    kies: kiesPersoon,
    spring: veilig(spring),
    wijzig,
  });
  toonMaskers(video, {
    wijzig: wijzigMasker,
    eindeHier: (n) => wijzigMasker(n, { tot: Math.max(frame, video.maskers[n].van) }),
    verwijder: (n) => stuurMaskers(video.maskers.filter((_, i) => i !== n)),
  });
}

const vernieuwInvoer = veilig(async () => {
  invoer = await haal("/api/invoer");
  toonInvoer(invoer, video?.naam, { open: veilig(open), verwijder: veilig(verwijderInvoer) });
});

const vernieuwUitvoer = veilig(async () => {
  toonUitvoer(await haal("/api/uitvoer"), { verwijder: veilig(async (naam) => { await haal(`/api/uitvoer/${encodeURIComponent(naam)}`, { methode: "DELETE" }); vernieuwUitvoer(); }) });
});

async function verwijderInvoer(naam) {
  await haal(`/api/invoer/${encodeURIComponent(naam)}`, { methode: "DELETE" });
  // De geopende video is dicht: opnieuw beginnen is het eenvoudigst
  if (video?.naam === naam) return location.reload();
  vernieuwInvoer();
}

// --- uploaden ----------------------------------------------------------------------------------

// Een XMLHttpRequest, want alleen die meldt de voortgang van een upload; de browser leest het
// bestand zelf in stukken van de schijf, ook bij tientallen gigabytes. `voortgang` krijgt de
// bytes die al binnen zijn.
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

// Eén bestand of alle bestanden van een gekozen map (een Sense-export), na elkaar, met één balk
async function upload(bestanden, begin = "", klaar = "") {
  const balk = $("upload");
  const totaal = bestanden.reduce((som, b) => som + b.size, 0) || 1;
  let gedaan = 0;
  try {
    if (begin) await haal(begin, { methode: "POST" });
    for (const [n, b] of bestanden.entries()) {
      // Bij een map is de eerste naam de mapnaam zelf, en die staat al in de url
      const pad = b.webkitRelativePath ? b.webkitRelativePath.split("/").slice(1).join("/") : b.name;
      if (bestanden.length > 1) meld(t("map_upload", { gedaan: n + 1, totaal: bestanden.length }));
      await stuur(`${begin ? begin + "/" : "/api/invoer/"}${kodeer(pad)}`, b, (geladen) => {
        balk.hidden = false;
        balk.value = ((gedaan + geladen) / totaal) * 100;
      });
      gedaan += b.size;
    }
    if (klaar) await haal(klaar, { methode: "POST" });
  } finally {
    balk.hidden = true;
  }
}

// --- taken -------------------------------------------------------------------------------------

const metTaak = (actie) => veilig(async (...args) => {
  await actie(...args);
  startTaak();
});

async function taakKlaar(taak) {
  if (taak.status === "mislukt") return meld(taak.uitkomst, true);
  if (taak.status === "geannuleerd") return meld(t("geannuleerd"));
  if (taak.soort === "analyse") {
    meld(t("analyse_klaar"));
    await toonVideo(await haal("/api/video"));
  } else {
    meld(t("export_klaar", { naam: taak.uitkomst }));
    vernieuwUitvoer();
  }
}

// Eerst nakijken wat twijfelachtig is (kort, onzeker, ongeblurd) en welke camera's ongewijzigd
// worden meegekopieerd; pas dan exporteren
const exporteer = veilig(async () => {
  const twijfels = await haal("/api/video/controle");
  const zonder = video.cameras.filter((c) => !c.geanalyseerd).map((c) => c.naam);
  if (!twijfels.length && !zonder.length) return startExport();
  const meer = video.cameras.length > 1;
  $("twijfels").replaceChildren(...twijfels.slice(0, 8).map((x) => el("li", { textContent: `${meer ? `${video.cameras[x.camera].naam}: ` : ""}${persoonNaam(x)} (${tijd(x.frame / video.fps)}, ${gedeeld("controle_reden", x.reden)})` })));
  $("ongeanalyseerd").hidden = !zonder.length;
  $("ongeanalyseerd").textContent = zonder.length ? t("ongeanalyseerd", { namen: zonder.join("\n") }) : "";
  $("nakijken").hidden = !twijfels.length;
  $("nakijken").onclick = async () => {
    $("controle").close();
    if (twijfels[0].camera !== video.camera) await kiesCamera(twijfels[0].camera);
    spring(twijfels[0].frame);
  };
  $("toch").onclick = () => { $("controle").close(); startExport(); };
  $("controle").showModal();
});

const startExport = metTaak(() => haal("/api/taak/export", { methode: "POST", body: {} }));

// --- opstarten ---------------------------------------------------------------------------------

function bouwKeuzelijsten() {
  $("standaard").replaceChildren(...MODI.map((m) => el("option", { value: m, textContent: t(`modus_${m}`) })));
  $("sterkte").replaceChildren(...STERKTES.map((s) => el("option", { value: s, textContent: t(`sterkte_${s}`) })));
}

function koppel() {
  $("bestand").addEventListener("change", veilig(async (e) => {
    const bestand = e.target.files[0];
    e.target.value = "";
    if (!bestand) return;
    await upload([bestand]);
    meld(t("upload_klaar", { naam: bestand.name }));
    await vernieuwInvoer();
  }));
  $("map").addEventListener("change", veilig(async (e) => {
    const bestanden = [...e.target.files];
    e.target.value = "";
    if (!bestanden.length) return;
    const naam = bestanden[0].webkitRelativePath.split("/")[0];
    const url = `/api/invoer-map/${encodeURIComponent(naam)}`;
    await upload(bestanden, url, `${url}/klaar`);
    meld(t("upload_klaar", { naam }));
    await vernieuwInvoer();
  }));
  $("schuif").addEventListener("input", veilig(() => spring(Number($("schuif").value))));
  $("vorig").addEventListener("click", veilig(() => spring(frame - 1)));
  $("volgend").addEventListener("click", veilig(() => spring(frame + 1)));
  $("afspelen").addEventListener("click", () => (afspelen ? stopAfspelen() : video && speel()));
  $("voorbeeld").addEventListener("change", veilig(() => beeld.opnieuw($("voorbeeld").checked)));
  for (const id of ["standaard", "sterkte", "omkeren"]) $(id).addEventListener("change", () => wijzig(algemeneKeuze()));
  $("rechthoek").addEventListener("click", () => kiesTekenvorm("rechthoek"));
  $("ellips").addEventListener("click", () => kiesTekenvorm("ellips"));
  $("analyseer").addEventListener("click", metTaak(() => haal("/api/taak/analyse", { methode: "POST", body: { kwaliteit: $("kwaliteit").value } })));
  $("exporteer").addEventListener("click", exporteer);
  $("doek").addEventListener("keydown", (e) => {
    const stap = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (stap && video) spring(frame + stap * (e.shiftKey ? 10 : 1));
    if (e.key === " ") $("afspelen").click();
  });
}

// De taal van de bezoeker: de eigen keuze (bewaard in de browser), anders die van de server
async function kiesTaal() {
  const { talen, standaard } = await haal("/api/talen");
  const code = talen[localStorage.getItem("taal")] ? localStorage.getItem("taal") : standaard;
  $("taal").replaceChildren(...Object.entries(talen).map(([c, naam]) => el("option", { value: c, textContent: naam, selected: c === code })));
  $("taal").addEventListener("change", () => {
    localStorage.setItem("taal", $("taal").value);
    location.reload();
  });
  return code;
}

async function start() {
  await laadTeksten(await kiesTaal());
  bouwKeuzelijsten();
  stopAfspelen();
  koppel();
  // Na een herlaad: de geopende video (als die er is) en een lopende taak pakken we weer op
  const info = await haal("/api/video");
  if (info) await toonVideo(info);
  vernieuwInvoer();
  vernieuwUitvoer();
  if ((await haal("/api/taak"))?.status === "bezig") startTaak();
}

start().catch((fout) => meld(fout.message, true));
