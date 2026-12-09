import { isSameMapping, mappingKey, outputTextClass } from "./api.js";

export function createTransitionTable({ onSelectMapping }) {
  const stateFilter = document.querySelector("#stateFilter");
  const mappingSearch = document.querySelector("#mappingSearch");
  const mappingRows = document.querySelector("#mappingRows");
  const mappingCount = document.querySelector("#mappingCount");

  let model = null;
  let session = null;
  let selectedMapping = null;

  function populateStateFilter(states) {
    const previous = stateFilter.value;
    stateFilter.replaceChildren();

    const allOption = document.createElement("option");
    allOption.value = "";
    allOption.textContent = "All states";
    stateFilter.append(allOption);

    for (const name of states) {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      stateFilter.append(option);
    }
    if (states.includes(previous)) {
      stateFilter.value = previous;
    }
  }

  function render() {
    if (!Array.isArray(model?.mappings)) return;
    const filterState = stateFilter.value;
    const search = mappingSearch.value.trim().toLowerCase();
    const latest = session?.last_result || session?.latest_transition || null;

    const rows = model.mappings.filter((mapping) => {
      const matchesState = !filterState || mapping.state === filterState;
      const searchable = [
        mapping.state,
        mapping.input,
        mapping.output,
        mapping.next_state,
      ].join(" ").toLowerCase();
      return matchesState && searchable.includes(search);
    });

    mappingRows.replaceChildren();
    mappingCount.textContent = `${rows.length} / ${model.mappings.length} mappings`;

    for (const mapping of rows) {
      const row = document.createElement("tr");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "mapping-row-button";
      button.dataset.mappingKey = mappingKey(mapping);
      if (session && mapping.state === session.current_state) {
        button.classList.add("current-state");
      }
      if (isSameMapping(mapping, selectedMapping)) {
        button.classList.add("selected");
      }
      if (latest && isSameMapping(mapping, latest)) {
        button.classList.add("selected");
      }

      for (const value of [
        mapping.state,
        mapping.input,
        mapping.output,
        mapping.next_state,
      ]) {
        const span = document.createElement("span");
        span.textContent = value;
        span.className = outputTextClass(value);
        button.append(span);
      }

      const cell = document.createElement("td");
      cell.colSpan = 4;
      cell.append(button);
      row.append(cell);
      button.addEventListener("click", () => {
        selectedMapping = mapping;
        onSelectMapping?.(mapping);
        render();
      });
      mappingRows.append(row);
    }
  }

  function setModel(nextModel) {
    if (
      !nextModel ||
      !Array.isArray(nextModel.states) ||
      !Array.isArray(nextModel.mappings)
    ) {
      return;
    }
    model = nextModel;
    populateStateFilter(nextModel.states);
    render();
  }

  function setSession(nextSession) {
    session = nextSession;
    render();
  }

  function setStateFilter(stateName) {
    stateFilter.value = stateName;
    render();
  }

  function setSelectedMapping(mapping) {
    selectedMapping = mapping;
    render();
  }

  stateFilter.addEventListener("change", render);
  mappingSearch.addEventListener("input", render);

  return {
    setModel,
    setSession,
    setStateFilter,
    setSelectedMapping,
    render,
  };
}
