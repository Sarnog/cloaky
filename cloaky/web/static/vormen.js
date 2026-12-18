// De meetkunde van maskers: tekenen, aanraken, verplaatsen en hoekpunten aanpassen.
// Ellips en rechthoek hebben twee tegenover elkaar liggende hoekpunten, een veelhoek er meer.

// Zet de omtrek van een vorm op het huidige pad
export function omtrek(context, vorm, punten) {
  if (vorm === "veelhoek") {
    punten.forEach(([x, y], i) => (i ? context.lineTo(x, y) : context.moveTo(x, y)));
    if (punten.length > 2) context.closePath();
    return;
  }
  const [[x1, y1], [x2, y2]] = punten;
  if (vorm === "ellips") context.ellipse((x1 + x2) / 2, (y1 + y2) / 2, Math.abs(x2 - x1) / 2, Math.abs(y2 - y1) / 2, 0, 0, 2 * Math.PI);
  else context.rect(x1, y1, x2 - x1, y2 - y1);
}

// De punten waaraan je een vorm kunt pakken: vier hoeken, of elk hoekpunt van een veelhoek
export function handvatten(vorm, punten) {
  if (vorm === "veelhoek") return punten;
  const [[x1, y1], [x2, y2]] = punten;
  return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];
}

// De punten nadat handvat `hoek` naar `naar` is gesleept (bij een veelhoek schuift één hoekpunt,
// anders blijft de tegenoverliggende hoek staan)
export function nieuwePunten(vorm, punten, hoek, naar) {
  if (vorm === "veelhoek") return punten.map((p, i) => (i === hoek ? naar : p));
  const tegenover = handvatten(vorm, punten)[(hoek + 2) % 4];
  return [
    [Math.min(tegenover[0], naar[0]), Math.min(tegenover[1], naar[1])],
    [Math.max(tegenover[0], naar[0]), Math.max(tegenover[1], naar[1])],
  ];
}

export const verplaats = (punten, dx, dy) => punten.map(([x, y]) => [x + dx, y + dy]);

// Ligt het punt in de vorm?
export function binnenVorm(vorm, punten, [x, y]) {
  if (vorm === "veelhoek") {
    let binnen = false;
    for (let i = 0, j = punten.length - 1; i < punten.length; j = i++) {
      const [xi, yi] = punten[i];
      const [xj, yj] = punten[j];
      if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) binnen = !binnen;
    }
    return binnen;
  }
  const [[x1, y1], [x2, y2]] = punten;
  if (vorm === "ellips") {
    const [a, b] = [Math.abs(x2 - x1) / 2 || 1e-6, Math.abs(y2 - y1) / 2 || 1e-6];
    return ((x - (x1 + x2) / 2) / a) ** 2 + ((y - (y1 + y2) / 2) / b) ** 2 <= 1;
  }
  return x >= x1 && x <= x2 && y >= y1 && y <= y2;
}

// Raakt het punt de vorm (van binnen) of zijn rand tot op `marge` pixels?
export function raakt(vorm, punten, punt, marge) {
  if (binnenVorm(vorm, punten, punt)) return true;
  const randen = vorm === "veelhoek" ? punten : handvatten(vorm, punten);
  return randen.some((a, i) => afstandTotLijn(punt, a, randen[(i + 1) % randen.length]) <= marge);
}

function afstandTotLijn([px, py], [ax, ay], [bx, by]) {
  const lengte2 = (bx - ax) ** 2 + (by - ay) ** 2 || 1e-6;
  const t = Math.max(0, Math.min(1, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / lengte2));
  return Math.hypot(px - (ax + t * (bx - ax)), py - (ay + t * (by - ay)));
}
