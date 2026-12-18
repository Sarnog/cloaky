// De pagina: houdt de toestand bij en verbindt beeld, afspelen, lijsten en server.
import { $, el } from "./dom.js";
import { Beeld } from "./beeld.js";
import { Afspeler } from "./afspelen.js";
import { Tijdlijn } from "./tijdlijn.js";
import { haal, laadTeksten, meld, t } from "./api.js";
import { toonControle, toonHelp, toonOver } from "./dialogen.js";
import { bouwSoorten, toonCameras, toonInvoer, toonMaskers, toonPersonen, toonUitvoer, vulKeuze } from "./lijsten.js";
import { volgTaak } from "./taak.js";
import { startThema } from "./thema.js";
import { uploadMap, uploadVideo } from "./uploaden.js";

const STERKTES = ["FIJN", "NORMAAL", "STERK", "ZWART"];
const MODI = ["persoon", "gezicht", "geen"];
const MODI_RIJ = ["", ...MODI];

let video = null;
// Het stuk dat geanalyseerd wordt (eerste en laatste frame); null: de hele video
let stuk = { begin: null, einde: null };
// Wat er getekend wordt: een vorm, of "object" (kader om iets dat meteen gevolgd wordt)
let tekenmodus = null;

const beeld = new Beeld({
  opKlik: (id, toevoegen) => kiesPersonen(id === null ? [] : [id], toevoegen),
  opKader: (ids, toevoegen) => kiesPersonen(ids, toevoegen),
  opMasker: (n) => kiesMasker(n),
  opGetekend: (vorm, punten) => getekend(vorm, punten),
  opMaskerPunten: (n, punten) => masker("sleutel", { index: n, frame: speler.frame, punten }),
});
const speler = new Afspeler({
  toon: (frame) => beeld.toon(frame, $("voorbeeld").checked).then((getoond) => getoond && tijdlijn.zetFrame(frame)),
  video: () => video,
  bijFout: (fout) => meld(fout.message, true),
});
const tijdlijn = new Tijdlijn((frame) => speler.spring(frame).catch(() => {}));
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

// Toont de info van de server; `naarFrame` zet de afspeler ook terug op dat frame
async function toonVideo(info, naarFrame = speler.frame) {
  video = info;
  beeld.zetVideo(info);
  $("project-opslaan").hidden = false;
  vulInstellingen();
  vernieuwLijsten();
  await speler.zet(Math.min(naarFrame, info.aantal - 1));
}

// Na een wijziging: lijsten, tijdlijn en beeld verversen zonder van frame te veranderen
async function ververs(info) {
  video = info;
  beeld.zetVideo(info);
  vernieuwLijsten();
  await beeld.opnieuw($("voorbeeld").checked);
}

const open = veilig(async (naam) => {
  speler.stop();
  beeld.selectie.clear();
  beeld.masker = null;
  stuk = { begin: null, einde: null };
  zetStuktekst();
  await toonVideo(await haal("/api/video", { methode: "POST", body: { naam } }), 0);
  vernieuwInvoer();
});

const kiesCamera = veilig(async (nummer) => {
  speler.stop();
  beeld.selectie.clear();
  beeld.masker = null;
  await toonVideo(await haal("/api/video/camera", { methode: "PUT", body: { camera: nummer } }));
});

// --- instellingen en keuzes --------------------------------------------------------------------

function vulInstellingen() {
  $("standaard").value = video.standaard;
  $("sterkte").value = video.sterkte;
  $("omkeren").checked = video.achtergrond;
  bouwSoorten(video.soorten, () => wijzig({ soorten: gekozenSoorten() }));
}

const gekozenSoorten = () => [...document.querySelectorAll("#soorten input:checked")].map((v) => v.value);
const algemeneKeuze = () => ({ standaard: $("standaard").value, sterkte: $("sterkte").value, achtergrond: $("omkeren").checked });

// Stuurt een wijziging naar de server en toont wat die er (gecontroleerd) van maakt
const wijzig = veilig(async (wijziging) => ververs(await haal("/api/video/keuze", { methode: "PATCH", body: wijziging })));

// --- personen kiezen ---------------------------------------------------------------------------

// Kiest precies deze personen; met `toevoegen` komen ze erbij of gaan ze eruit
function kiesPersonen(ids, toevoegen) {
  if (!toevoegen) beeld.selectie = new Set(ids);
  else for (const id of ids) beeld.selectie.has(id) ? beeld.selectie.delete(id) : beeld.selectie.add(id);
  vernieuwLijsten();
  if (beeld._plaatje) beeld.herteken();
}

// Zet alle gekozen personen op de volgende blurmodus (die van de eerste telt)
function wisselSelectie() {
  const ids = video.personen.filter((p) => beeld.selectie.has(p.id));
  if (!ids.length) return;
  const volgende = MODI_RIJ[(MODI_RIJ.indexOf(ids[0].modus) + 1) % MODI_RIJ.length];
  wijzig({ afwijkend: Object.fromEntries(ids.map((p) => [p.id, volgende])) });
}

const wissel = veilig(async (id) => ververs(await haal("/api/video/wissel", { methode: "POST", body: { id, frame: speler.frame } })));

const ongedaan = veilig(async (stap) => ververs(await haal("/api/video/ongedaan", { methode: "POST", body: { stap } })));

// --- maskers -----------------------------------------------------------------------------------

const masker = veilig(async (actie, gegevens) => ververs(await haal(`/api/video/masker/${actie}`, { methode: "POST", body: gegevens })));

function kiesMasker(n) {
  beeld.masker = n;
  vernieuwLijsten();
  if (beeld._plaatje) beeld.herteken();
}

function kiesTekenmodus(modus) {
  tekenmodus = tekenmodus === modus ? null : modus;
  beeld.zetTekenvorm(tekenmodus === "object" ? "rechthoek" : tekenmodus);
  for (const id of ["rechthoek", "ellips", "veelhoek", "object"]) $(id).classList.toggle("actief", tekenmodus === id);
  const hulp = { veelhoek: "teken_veelhoek", object: "masker_object_hulp" }[tekenmodus] ?? "teken_slepen";
  $("tekenhulp").hidden = !tekenmodus;
  $("tekenhulp").textContent = t(hulp, { app: "Cloaky" });
}

// Een getekende vorm wordt een nieuw masker; bij "object" meteen ook automatisch gevolgd
const getekend = veilig(async (vorm, punten) => {
  const volgen = tekenmodus === "object";
  kiesTekenmodus(tekenmodus);
  await masker("nieuw", { vorm, frame: speler.frame, punten });
  beeld.masker = video.maskers.length - 1;
  vernieuwLijsten();
  if (volgen) await volgMasker(beeld.masker);
});

const volgMasker = metTaak((n) => haal("/api/taak/volg", { methode: "POST", body: { index: n, frame: speler.frame } }));

// De vorm zoals hij nu in beeld is wordt een sleutelframe op dit frame
function sleutelHier(n) {
  const punten = beeld.maskerPunten(n);
  if (punten) masker("sleutel", { index: n, frame: speler.frame, punten });
}

// --- analyse -----------------------------------------------------------------------------------

function zetStuktekst() {
  const { begin, einde } = stuk;
  const fps = video?.fps ?? 1;
  $("stuk-tekst").textContent = begin === null && einde === null
    ? t("stuk_geen")
    : t("stuk_tekst", { van: tijdTekst((begin ?? 0) / fps), tot: tijdTekst(einde === null ? video.aantal / fps : (einde + 1) / fps) });
}

const tijdTekst = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

function zetStuk(veld) {
  if (!video) return;
  stuk[veld] = speler.frame;
  zetStuktekst();
}

const analyseer = metTaak(() => {
  const body = { kwaliteit: $("kwaliteit").value, interval: $("interval").value === "" ? null : Number($("interval").value) };
  if (stuk.begin !== null || stuk.einde !== null) body.stuk = [stuk.begin ?? 0, stuk.einde ?? video.aantal - 1];
  return haal("/api/taak/analyse", { methode: "POST", body });
});

const batch = metTaak(() => haal("/api/taak/batch", { methode: "POST", body: { kwaliteit: $("kwaliteit").value } }));

const kiesApparaat = veilig(async () => {
  await haal("/api/apparaten", { methode: "PUT", body: { keuze: $("apparaat").value } });
  meld(t("apparaat_gekozen"));
});

// --- lijsten -----------------------------------------------------------------------------------

function vernieuwLijsten() {
  toonCameras(video, kiesCamera);
  toonPersonen(video, beeld.selectie, { kies: kiesPersoonKlik, spring: veilig((f) => speler.spring(f)), wijzig, wissel });
  toonMaskers(video, beeld.masker, {
    kies: kiesMasker,
    wijzig: (n, velden) => masker("wijzig", { index: n, ...velden }),
    bereik: (n, begin) => masker("bereik", { index: n, frame: speler.frame, begin }),
    sleutel: sleutelHier,
    volg: (n) => volgMasker(n),
    verwijder: (n) => masker("verwijder", { index: n }),
  });
  tijdlijn.zetVideo(video, beeld.selectie);
  $("ongedaan").disabled = $("opnieuw").disabled = false;
}

const kiesPersoonKlik = (id, toevoegen) => kiesPersonen([id], toevoegen);

const vernieuwInvoer = veilig(async () => {
  toonInvoer(await haal("/api/invoer"), video?.naam, { open, verwijder: veilig(verwijderInvoer) });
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

// --- taken -------------------------------------------------------------------------------------

// Start een taak en volgt hem; de actie vraagt de server erom
function metTaak(actie) {
  return veilig(async (...args) => {
    await actie(...args);
    startTaak();
  });
}

async function taakKlaar(taak) {
  if (taak.status === "mislukt") return meld(taak.uitkomst, true);
  if (taak.status === "geannuleerd") return meld(t("geannuleerd"));
  if (taak.soort === "analyse" || taak.soort === "volg") {
    meld(t(`${taak.soort}_klaar`));
    await toonVideo(await haal("/api/video"));
  } else {
    meld(t(`${taak.soort}_klaar`, { naam: taak.uitkomst }));
    vernieuwUitvoer();
  }
}

// Eerst nakijken wat twijfelachtig is; pas dan exporteren
const exporteer = veilig(async () => {
  const twijfels = await haal("/api/video/controle");
  if (!twijfels.length && video.cameras.every((c) => c.geanalyseerd)) return startExport();
  toonControle(video, twijfels, {
    nakijken: async (x) => {
      if (x.camera !== video.camera) await kiesCamera(x.camera);
      speler.spring(x.frame);
    },
    doorgaan: startExport,
  });
});

const startExport = metTaak(() => haal("/api/taak/export", { methode: "POST", body: {} }));

// --- opstarten ---------------------------------------------------------------------------------

async function kiesInvoer(upload) {
  await upload();
  await vernieuwInvoer();
}

const projectOpenen = veilig(async (bestand) => {
  await toonVideo(await haal("/api/video/project", { methode: "PUT", body: bestand }));
  meld(t("project_geladen"));
});

async function bouwKeuzelijsten() {
  vulKeuze($("standaard"), MODI.map((m) => [t(`modus_${m}`), m]));
  vulKeuze($("sterkte"), STERKTES.map((s) => [t(`sterkte_${s}`), s]));
  vulKeuze($("interval"), t("interval_keuzes"));
  const { apparaten, gekozen } = await haal("/api/apparaten");
  vulKeuze($("apparaat"), [[t("apparaat_automatisch"), null], ...Object.entries(apparaten).map(([id, naam]) => [`${id}: ${naam}`, id])], gekozen);
}

function koppel() {
  $("bestand").addEventListener("change", veilig(async (e) => {
    const [bestand] = e.target.files;
    e.target.value = "";
    if (!bestand) return;
    await kiesInvoer(() => uploadVideo(bestand));
    meld(t("upload_klaar", { naam: bestand.name }));
  }));
  $("map").addEventListener("change", veilig(async (e) => {
    const bestanden = [...e.target.files];
    e.target.value = "";
    if (!bestanden.length) return;
    let naam;
    await kiesInvoer(async () => { naam = await uploadMap(bestanden); });
    meld(t("upload_klaar", { naam }));
  }));
  $("project-openen").addEventListener("change", (e) => {
    const [bestand] = e.target.files;
    e.target.value = "";
    if (bestand && video) projectOpenen(bestand);
  });
  $("voorbeeld").addEventListener("change", veilig(() => beeld.opnieuw($("voorbeeld").checked)));
  for (const id of ["standaard", "sterkte", "omkeren"]) $(id).addEventListener("change", () => wijzig(algemeneKeuze()));
  $("apparaat").addEventListener("change", kiesApparaat);
  for (const vorm of ["rechthoek", "ellips", "veelhoek", "object"]) $(vorm).addEventListener("click", () => video && kiesTekenmodus(vorm));
  $("analyseer").addEventListener("click", () => video && analyseer());
  $("batch").addEventListener("click", batch);
  $("stuk-begin").addEventListener("click", () => zetStuk("begin"));
  $("stuk-einde").addEventListener("click", () => zetStuk("einde"));
  $("stuk-alles").addEventListener("click", () => { stuk = { begin: null, einde: null }; zetStuktekst(); });
  $("selectie-wissel").addEventListener("click", wisselSelectie);
  $("selectie-wis").addEventListener("click", () => kiesPersonen([], false));
  $("exporteer").addEventListener("click", () => video && exporteer());
  $("ongedaan").addEventListener("click", () => ongedaan(-1));
  $("opnieuw").addEventListener("click", () => ongedaan(1));
  $("zoom-in").addEventListener("click", () => beeld.zoom(1.5));
  $("zoom-uit").addEventListener("click", () => beeld.zoom(1 / 1.5));
  $("zoom-herstel").addEventListener("click", () => beeld.herstelZoom());
  $("gebeurtenis-vorig").addEventListener("click", () => video && speler.springGebeurtenis(-1));
  $("gebeurtenis-volgend").addEventListener("click", () => video && speler.springGebeurtenis(1));
  $("help-knop").addEventListener("click", toonHelp);
  $("over-knop").addEventListener("click", veilig(toonOver));
  document.addEventListener("keydown", sneltoets);
}

// Sneltoetsen gelden overal behalve in een tekstveld of keuzelijst
function sneltoets(e) {
  if (!video || e.target.closest("input[type=text], select, textarea, dialog")) return;
  const ctrl = e.ctrlKey || e.metaKey;
  const stap = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (stap) speler.spring(speler.frame + stap * (e.shiftKey ? 10 : 1));
  else if (e.key === " ") speler.wissel();
  else if (e.key === "[" || e.key === "]") speler.versnel(e.key === "]" ? 1 : -1);
  else if (ctrl && e.key.toLowerCase() === "z") ongedaan(e.shiftKey ? 1 : -1);
  else if (ctrl && e.key.toLowerCase() === "y") ongedaan(1);
  else if (ctrl && e.key.toLowerCase() === "d") kiesPersonen([], false);
  else if (!ctrl && e.key.toLowerCase() === "b") wisselSelectie();
  else if (e.key === "Enter") beeld.sluitVeelhoek();
  else if (e.key === "Escape" && tekenmodus) kiesTekenmodus(tekenmodus);
  else return;
  e.preventDefault();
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
  startThema();
  await bouwKeuzelijsten();
  zetStuktekst();
  koppel();
  // Na een herlaad: de geopende video (als die er is) en een lopende taak pakken we weer op
  const info = await haal("/api/video");
  if (info) await toonVideo(info);
  vernieuwInvoer();
  vernieuwUitvoer();
  if ((await haal("/api/taak"))?.status === "bezig") startTaak();
}

start().catch((fout) => meld(fout.message, true));
