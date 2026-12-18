// Kleine hulpjes om elementen te maken. Tekst gaat altijd via textContent, nooit als HTML:
// bestandsnamen en eigen namen komen van buiten.
export const $ = (id) => document.getElementById(id);

export function el(tag, eigenschappen = {}, ...kinderen) {
  const element = Object.assign(document.createElement(tag), eigenschappen);
  element.append(...kinderen);
  return element;
}

// Vervangt de kinderen van een lijst; een lege lijst toont `leeg` als melding (als die er is)
export function vul(lijst, items, leeg) {
  lijst.replaceChildren(...(items.length || !leeg ? items : [el("li", { className: "leeg", textContent: leeg })]));
}
