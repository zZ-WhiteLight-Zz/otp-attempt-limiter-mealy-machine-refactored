import { mappingLabel } from "./api.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const DEFAULT_SELECTION_PROMPT =
  "Select a transition to inspect its source, input, output, and destination.";

function getNodePositions(states) {
  const positions = new Map();
  const activeX = [340, 515, 690];
  for (let index = 0; index < states.length; index += 1) {
    let point;
    if (index === 0) {
      point = { x: 90, y: 300 };
    } else if (index >= 1 && index <= 3) {
      point = { x: activeX[index - 1], y: 130 };
    } else if (index >= 4 && index <= 6) {
      point = { x: activeX[index - 4], y: 300 };
    } else if (index >= 7 && index <= 9) {
      point = { x: activeX[index - 7], y: 470 };
    } else if (index >= 10 && index <= 12) {
      point = { x: 925, y: [130, 300, 470][index - 10] };
    } else if (index === 13) {
      point = { x: 1150, y: 230 };
    } else if (index === 14) {
      point = { x: 1150, y: 435 };
    } else {
      point = { x: 250 + (index % 5) * 180, y: 545 };
    }
    positions.set(states[index], point);
  }
  return positions;
}

export function createDiagramController({ onSelectState, onSelectMapping }) {
  const section = document.querySelector("#diagramSection");
  const svg = document.querySelector("#stateDiagram");
  const layer = document.querySelector("#diagramLayer");
  const scroller = document.querySelector("#diagramScroller");
  const zoomInBtn = document.querySelector("#zoomInBtn");
  const zoomOutBtn = document.querySelector("#zoomOutBtn");
  const zoomResetBtn = document.querySelector("#zoomResetBtn");
  const selectedTransition = document.querySelector("#selectedTransition");

  const view = {
    signature: "",
    selectedEdge: null,
    selectedMapping: null,
    zoom: 1,
    panX: 0,
    panY: 0,
    dragging: null,
  };

  function updateTransform() {
    layer.setAttribute(
      "transform",
      `translate(${view.panX} ${view.panY}) scale(${view.zoom})`,
    );
  }

  function changeZoom(factor) {
    view.zoom = Math.max(0.65, Math.min(2.2, view.zoom * factor));
    updateTransform();
  }

  function resetView() {
    view.zoom = 1;
    view.panX = 0;
    view.panY = 0;
    updateTransform();
  }

  function updateHighlights(session) {
    const latest = session
      ? session.latest_transition || session.last_result
      : null;
    for (const node of layer.querySelectorAll(".node")) {
      node.classList.toggle("current", node.dataset.state === session?.current_state);
      node.classList.toggle("previous", node.dataset.state === latest?.previous_state);
    }
    const latestKey = latest
      ? `${latest.previous_state}\u0000${latest.next_state}`
      : null;
    for (const edge of layer.querySelectorAll(".edge-group")) {
      edge.classList.toggle("latest", edge.dataset.edgeKey === latestKey);
      edge.classList.toggle("selected", edge.dataset.edgeKey === view.selectedEdge);
    }
  }

  function selectEdge(key, mappings) {
    view.selectedEdge = key;
    view.selectedMapping = mappings[0];
    const labels = mappings.map(mappingLabel).join("  ·  ");
    selectedTransition.textContent =
      `${mappings[0].state} → ${mappings[0].next_state}  |  ${labels}`;
    onSelectMapping?.(mappings[0]);
  }

  function selectMapping(mapping) {
    view.selectedMapping = mapping;
    view.selectedEdge = `${mapping.state}\u0000${mapping.next_state}`;
    selectedTransition.textContent =
      `${mapping.state}  ·  ${mapping.input} / ${mapping.output}  →  ${mapping.next_state}`;
  }

  function clearSelection() {
    view.selectedMapping = null;
    view.selectedEdge = null;
    selectedTransition.textContent = DEFAULT_SELECTION_PROMPT;
  }

  function render(states, mappings) {
    if (!Array.isArray(states) || !Array.isArray(mappings)) return;
    const signature = JSON.stringify([states, mappings]);
    if (signature === view.signature) return;
    view.signature = signature;

    layer.replaceChildren();
    const positions = getNodePositions(states);
    const groups = new Map();

    for (const mapping of mappings) {
      const key = `${mapping.state}\u0000${mapping.next_state}`;
      if (!groups.has(key)) groups.set(key, []);
      groups.get(key).push(mapping);
    }

    let edgeIndex = 0;
    for (const [key, groupedMappings] of groups) {
      const [source, destination] = key.split("\u0000");
      const start = positions.get(source);
      const end = positions.get(destination);
      if (!start || !end) continue;

      const edge = document.createElementNS(SVG_NS, "g");
      edge.classList.add("edge-group");
      edge.dataset.source = source;
      edge.dataset.destination = destination;
      edge.dataset.edgeKey = key;
      edge.setAttribute("tabindex", "0");
      edge.setAttribute("role", "button");
      edge.setAttribute("aria-label", groupedMappings.map(mappingLabel).join("; "));

      const path = document.createElementNS(SVG_NS, "path");
      path.classList.add("edge-path");
      let labelX;
      let labelY;
      if (source === destination) {
        const radius = 39;
        path.setAttribute(
          "d",
          `M ${start.x - 19} ${start.y - radius + 1} C ${start.x - 70} ${start.y - radius - 65}, ${start.x + 70} ${start.y - radius - 65}, ${start.x + 19} ${start.y - radius + 1}`,
        );
        labelX = start.x;
        labelY = start.y - radius - 52;
      } else {
        const dx = end.x - start.x;
        const dy = end.y - start.y;
        const length = Math.max(1, Math.hypot(dx, dy));
        const offset = ((edgeIndex % 3) - 1) * 25;
        const controlX = (start.x + end.x) / 2 - (dy / length) * offset;
        const controlY = (start.y + end.y) / 2 + (dx / length) * offset;
        path.setAttribute(
          "d",
          `M ${start.x} ${start.y} Q ${controlX} ${controlY} ${end.x} ${end.y}`,
        );
        labelX = (start.x + 2 * controlX + end.x) / 4;
        labelY = (start.y + 2 * controlY + end.y) / 4 - 7;
      }
      edge.append(path);

      const label = groupedMappings.length === 1
        ? mappingLabel(groupedMappings[0])
        : `${groupedMappings.length} mappings`;
      const labelWidth = Math.max(54, label.length * 5.2 + 13);
      const labelBackground = document.createElementNS(SVG_NS, "rect");
      labelBackground.classList.add("edge-label-bg");
      labelBackground.setAttribute("x", String(labelX - labelWidth / 2));
      labelBackground.setAttribute("y", String(labelY - 8));
      labelBackground.setAttribute("width", String(labelWidth));
      labelBackground.setAttribute("height", "16");
      labelBackground.setAttribute("rx", "5");
      edge.append(labelBackground);

      const labelText = document.createElementNS(SVG_NS, "text");
      labelText.classList.add("edge-label");
      labelText.setAttribute("x", String(labelX));
      labelText.setAttribute("y", String(labelY + 3));
      labelText.textContent = label;
      edge.append(labelText);

      const tooltip = document.createElementNS(SVG_NS, "title");
      tooltip.textContent = groupedMappings.map(mappingLabel).join("\n");
      edge.append(tooltip);

      edge.addEventListener("click", () => selectEdge(key, groupedMappings));
      edge.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          selectEdge(key, groupedMappings);
        }
      });
      layer.append(edge);
      edgeIndex += 1;
    }

    for (const name of states) {
      const point = positions.get(name);
      const node = document.createElementNS(SVG_NS, "g");
      node.classList.add("node");
      node.dataset.state = name;
      node.setAttribute("role", "button");
      node.setAttribute("tabindex", "0");
      node.setAttribute("aria-label", `State ${name}`);

      const shape = document.createElementNS(SVG_NS, "rect");
      shape.classList.add("node-shape");
      shape.setAttribute("x", String(point.x - 48));
      shape.setAttribute("y", String(point.y - 22));
      shape.setAttribute("width", "96");
      shape.setAttribute("height", "44");
      shape.setAttribute("rx", "11");
      node.append(shape);

      const label = document.createElementNS(SVG_NS, "text");
      label.classList.add("node-label");
      label.setAttribute("x", String(point.x));
      label.setAttribute("y", String(point.y + 1));
      label.textContent = name;
      node.append(label);

      if (name === "verified" || name === "locked") {
        node.classList.add("terminal");
        const subtitle = document.createElementNS(SVG_NS, "text");
        subtitle.classList.add("node-subtitle");
        subtitle.setAttribute("x", String(point.x));
        subtitle.setAttribute("y", String(point.y + 14));
        subtitle.textContent = "terminal";
        node.append(subtitle);
      }

      node.addEventListener("click", () => onSelectState?.(name));
      node.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onSelectState?.(name);
        }
      });
      layer.append(node);
    }

    resetView();
  }

  function mountBefore(referenceElement) {
    if (section.parentElement !== referenceElement.parentElement) {
      referenceElement.before(section);
    }
  }

  function mountInside(container) {
    if (section.parentElement !== container) {
      container.append(section);
    }
  }

  // Install pan/zoom interactions once.
  zoomInBtn.addEventListener("click", () => changeZoom(1.2));
  zoomOutBtn.addEventListener("click", () => changeZoom(1 / 1.2));
  zoomResetBtn.addEventListener("click", resetView);
  scroller.addEventListener(
    "wheel",
    (event) => {
      event.preventDefault();
      changeZoom(event.deltaY < 0 ? 1.08 : 1 / 1.08);
    },
    { passive: false },
  );
  svg.addEventListener("pointerdown", (event) => {
    if (event.target.closest(".node, .edge-group")) return;
    view.dragging = {
      x: event.clientX,
      y: event.clientY,
      panX: view.panX,
      panY: view.panY,
    };
    svg.setPointerCapture(event.pointerId);
  });
  svg.addEventListener("pointermove", (event) => {
    if (!view.dragging) return;
    const scale = svg.clientWidth / 1320 || 1;
    view.panX = view.dragging.panX + (event.clientX - view.dragging.x) / scale;
    view.panY = view.dragging.panY + (event.clientY - view.dragging.y) / scale;
    updateTransform();
  });
  svg.addEventListener("pointerup", () => {
    view.dragging = null;
  });
  svg.addEventListener("pointercancel", () => {
    view.dragging = null;
  });

  return {
    render,
    mountBefore,
    mountInside,
    updateHighlights,
    selectMapping,
    clearSelection,
  };
}
