import "./styles.css";
import { allCells } from "./grid";

const root = document.querySelector("#grid");
if (root) {
  root.innerHTML = allCells()
    .map((cell) => `<div class="grid-cell">${cell}</div>`)
    .join("");
}

window.addEventListener("fury-grid", ((event: CustomEvent<boolean>) => {
  root?.classList.toggle("visible", Boolean(event.detail));
}) as EventListener);
