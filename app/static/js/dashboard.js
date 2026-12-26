"use strict";

/* ==========================================
   FlowDocs AI - Integration Dashboard
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  const dashboard = document.getElementById("integration-dashboard");

  if (dashboard) {
    initializeDashboard(dashboard);
  }
});

/* ==========================================
   Dashboard Initialization
   ========================================== */

function initializeDashboard(dashboard) {
  const getElement = (id) => document.getElementById(id);

  const elements = {
    loading: getElement("dashboard-loading"),
    empty: getElement("dashboard-empty"),
    error: getElement("dashboard-error"),
    errorMessage: getElement("dashboard-error-message"),
    content: getElement("dashboard-content"),

    refreshButton: getElement("dashboard-refresh-btn"),
    retryButton: getElement("dashboard-retry-btn"),

    flowList: getElement("dashboard-flow-list"),
    flowCount: getElement("dashboard-flow-count"),
    flowSearch: getElement("dashboard-flow-search"),
    flowSearchEmpty: getElement("dashboard-flow-search-empty"),

    selectedName: getElement("selected-flow-name"),
    selectedFile: getElement("selected-flow-file"),
    selectedVersion: getElement("selected-flow-version"),

    flowStatistics: getElement("dashboard-flow-statistics"),
    participants: getElement("dashboard-participants"),
    processes: getElement("dashboard-processes"),
    adapters: getElement("dashboard-adapters"),

    componentSearch: getElement("dashboard-component-search"),
    componentTable: getElement("dashboard-component-table"),
    componentEmpty: getElement("dashboard-component-empty"),

    graphStatistics: getElement("dashboard-graph-statistics"),
    graphViewport: getElement("dashboard-graph-viewport"),
    connectionTable: getElement("dashboard-connection-table"),

    resourceTable: getElement("dashboard-resource-table"),
    parameterTable: getElement("dashboard-parameter-table"),
    warnings: getElement("dashboard-warnings"),

    announcement: getElement("dashboard-announcement"),

    tabs: Array.from(dashboard.querySelectorAll("[data-dashboard-tab]")),
  };

  const state = {
    flows: [],
    summary: {},
    selectedFlowId: null,
    activeTab: "overview",
    components: [],
    controller: null,
    requestId: 0,
  };

  /* ======================================
     General Helpers
     ====================================== */

  function asArray(value) {
    return Array.isArray(value) ? value : [];
  }

  function displayValue(value, fallback = "—") {
    if (value === null || value === undefined || value === "") {
      return fallback;
    }

    if (typeof value === "boolean") {
      return value ? "Yes" : "No";
    }

    if (typeof value === "number") {
      return Number.isFinite(value)
        ? new Intl.NumberFormat().format(value)
        : fallback;
    }

    return typeof value === "string" ? value : fallback;
  }

  function formatLabel(value) {
    const text = displayValue(value);

    if (text === "—") {
      return text;
    }

    return text
      .replace(/([a-z0-9])([A-Z])/g, "$1 $2")
      .replace(/[_-]+/g, " ")
      .replace(/\b\w/g, (character) => character.toUpperCase());
  }

  function formatBytes(value) {
    if (typeof value !== "number" || !Number.isFinite(value) || value < 0) {
      return "—";
    }

    if (value < 1024) {
      return `${value} B`;
    }

    if (value < 1024 * 1024) {
      return `${(value / 1024).toFixed(2)} KB`;
    }

    return `${(value / (1024 * 1024)).toFixed(2)} MB`;
  }

  function createElement(tag, className = "", text = null) {
    const element = document.createElement(tag);

    if (className) {
      element.className = className;
    }

    if (text !== null) {
      element.textContent = displayValue(text);
    }

    return element;
  }

  function createIcon(name) {
    const icon = document.createElement("i");

    icon.setAttribute("data-lucide", name);

    icon.setAttribute("aria-hidden", "true");

    return icon;
  }

  function refreshIcons() {
    if (window.lucide && typeof window.lucide.createIcons === "function") {
      window.lucide.createIcons();
    }
  }

  function announce(message) {
    elements.announcement.textContent = message;
  }

  /* ======================================
     Documentation Status Synchronization
     ====================================== */

  function notifyDocumentationRefresh() {
    document.dispatchEvent(new CustomEvent("flowdocs:dashboard-refreshed"));
  }

  /* ======================================
     Badge Creation
     ====================================== */

  function createBadge(text, variant = "") {
    return createElement(
      "span",

      `dashboard-badge ${variant}`.trim(),

      text,
    );
  }

  function createBooleanBadge(value) {
    if (typeof value !== "boolean") {
      return createBadge("Unknown");
    }

    return createBadge(
      value ? "Yes" : "No",

      value ? "dashboard-badge-success" : "",
    );
  }

  /* ======================================
     Empty Content Placeholder
     ====================================== */

  function showPlaceholder(
    container,
    message,
    iconName = "inbox",
    success = false,
  ) {
    const placeholder = createElement(
      "div",

      success
        ? "dashboard-placeholder dashboard-placeholder-success"
        : "dashboard-placeholder",
    );

    placeholder.append(
      createIcon(iconName),

      createElement("p", "", message),
    );

    container.replaceChildren(placeholder);
  }

  /* ======================================
     Dashboard State Management
     ====================================== */

  function showState(currentState, message = "") {
    const states = {
      loading: elements.loading,

      empty: elements.empty,

      error: elements.error,

      content: elements.content,
    };

    Object.entries(states).forEach(([name, element]) => {
      element.hidden = name !== currentState;
    });

    if (currentState === "error") {
      elements.errorMessage.textContent = message;

      announce(message);
    }

    dashboard.setAttribute(
      "aria-busy",

      currentState === "loading" ? "true" : "false",
    );
  }

  function setRefreshing(refreshing) {
    elements.refreshButton.disabled = refreshing;

    elements.retryButton.disabled = refreshing;

    elements.refreshButton.classList.toggle(
      "dashboard-refreshing",

      refreshing,
    );
  }

  /* ======================================
     Retrieve Integration Analysis
     ====================================== */

  async function loadAnalysis(refreshDocumentation = false) {
    if (state.controller) {
      state.controller.abort();
    }

    const controller = new AbortController();

    const requestId = ++state.requestId;

    state.controller = controller;

    showState("loading");

    setRefreshing(true);

    try {
      const response = await fetch(
        dashboard.dataset.analysisUrl,

        {
          method: "GET",

          credentials: "same-origin",

          cache: "no-store",

          headers: {
            Accept: "application/json",
          },

          signal: controller.signal,
        },
      );

      if (requestId !== state.requestId) {
        return;
      }

      if (response.status === 404 || response.status === 410) {
        state.flows = [];

        state.summary = {};

        state.selectedFlowId = null;

        state.components = [];

        showState("empty");

        announce("No active integration analysis is available.");

        if (refreshDocumentation) {
          notifyDocumentationRefresh();
        }

        return;
      }

      if (response.status === 429) {
        showState(
          "error",

          "Too many requests. Please wait before refreshing.",
        );

        return;
      }

      if (!response.ok) {
        throw new Error("Integration analysis request failed.");
      }

      const payload = await response.json();

      if (requestId !== state.requestId) {
        return;
      }

      if (!payload.success || !payload.data) {
        throw new Error("Invalid integration analysis response.");
      }

      state.flows = asArray(payload.data.integration_flows);

      state.summary = payload.data.summary || {};

      if (!state.flows.length) {
        showState("empty");

        if (refreshDocumentation) {
          notifyDocumentationRefresh();
        }

        return;
      }

      renderSummary();

      const previousSelection = state.flows.find(
        (flow) => flow.flow_id === state.selectedFlowId,
      );

      const selectedFlow = previousSelection || state.flows[0];

      elements.flowSearch.value = "";

      selectFlow(selectedFlow.flow_id);

      showState("content");

      announce(`${state.flows.length} integration flow(s) loaded.`);

      if (refreshDocumentation) {
        notifyDocumentationRefresh();
      }
    } catch (error) {
      if (error.name === "AbortError" || requestId !== state.requestId) {
        return;
      }

      showState(
        "error",

        "Unable to load integration analysis. Please try again.",
      );
    } finally {
      if (requestId === state.requestId) {
        state.controller = null;

        setRefreshing(false);

        refreshIcons();
      }
    }
  }

  /* ======================================
     Overall Integration Statistics
     ====================================== */

  function renderSummary() {
    dashboard.querySelectorAll("[data-summary]").forEach((element) => {
      const key = element.dataset.summary;

      const value =
        key === "integration_flows" ? state.flows.length : state.summary[key];

      element.textContent = displayValue(value);
    });

    elements.flowCount.textContent = displayValue(state.flows.length);
  }

  /* ======================================
     Integration Flow Sidebar
     ====================================== */

  function renderFlowList() {
    const query = elements.flowSearch.value.trim().toLowerCase();

    const fragment = document.createDocumentFragment();

    const filteredFlows = state.flows.filter((flow) => {
      const searchText = [flow.name, flow.file_name, flow.version, flow.flow_id]
        .filter((value) => typeof value === "string")
        .join(" ")
        .toLowerCase();

      return searchText.includes(query);
    });

    filteredFlows.forEach((flow) => {
      const selected = flow.flow_id === state.selectedFlowId;

      const button = createElement(
        "button",

        selected ? "dashboard-flow-item is-active" : "dashboard-flow-item",
      );

      button.type = "button";

      button.dataset.flowId = flow.flow_id;

      button.setAttribute(
        "aria-current",

        selected ? "true" : "false",
      );

      const iconBox = createElement(
        "span",

        "dashboard-flow-item-icon",
      );

      iconBox.append(createIcon("workflow"));

      const content = createElement(
        "span",

        "dashboard-flow-item-content",
      );

      const name = createElement(
        "span",

        "dashboard-flow-item-name",

        flow.name || flow.file_name || "Integration Flow",
      );

      name.title = name.textContent;

      const metadata = createElement(
        "span",

        "dashboard-flow-item-meta",

        flow.version
          ? `Version ${flow.version}`
          : flow.file_name || "Version unavailable",
      );

      content.append(
        name,

        metadata,
      );

      button.append(
        iconBox,

        content,
      );

      button.addEventListener("click", () => {
        selectFlow(flow.flow_id);

        Array.from(elements.flowList.children)
          .find((item) => item.dataset.flowId === flow.flow_id)
          ?.focus();
      });

      fragment.append(button);
    });

    elements.flowList.replaceChildren(fragment);

    elements.flowSearchEmpty.hidden = filteredFlows.length > 0;

    refreshIcons();
  }

  /* ======================================
     Integration Flow Selection
     ====================================== */

  function selectFlow(flowId) {
    const flow = state.flows.find((item) => item.flow_id === flowId);

    if (!flow) {
      return;
    }

    state.selectedFlowId = flowId;

    elements.selectedName.textContent = displayValue(
      flow.name || flow.file_name,
    );

    elements.selectedFile.textContent = displayValue(flow.file_name);

    elements.selectedVersion.textContent = flow.version
      ? `Version ${flow.version}`
      : "Version unavailable";

    elements.componentSearch.value = "";

    renderFlowList();

    renderFlowStatistics(flow);

    renderParticipants(flow);

    renderProcesses(flow);

    renderAdapters(flow);

    state.components = collectComponents(flow);

    renderComponents();

    renderExecutionGraph(flow);

    renderResources(flow);

    renderParameters(flow);

    renderWarnings(flow);

    refreshIcons();

    announce(
      `Selected integration flow: ${displayValue(flow.name || flow.file_name)}`,
    );
  }

  /* ======================================
     Individual Flow Statistics
     ====================================== */

  function renderFlowStatistics(flow) {
    const statistics = flow.statistics || {};

    const fields = [
      ["Processes", "processes"],

      ["Participants", "participants"],

      ["Adapters", "adapters"],

      ["Components", "components"],

      ["Subprocesses", "subprocesses"],

      ["Sequence Flows", "sequence_flows"],

      ["Message Flows", "message_flows"],

      ["Resources", "resources"],

      ["Parameters", "parameters"],

      ["Graph Nodes", "graph_nodes"],

      ["Graph Edges", "graph_edges"],

      ["Warnings", "warning_count"],
    ];

    const fragment = document.createDocumentFragment();

    fields.forEach(([label, key]) => {
      const card = createElement(
        "div",

        "dashboard-flow-stat-card",
      );

      card.append(
        createElement("dt", "", label),

        createElement(
          "dd",

          "",

          displayValue(statistics[key]),
        ),
      );

      fragment.append(card);
    });

    elements.flowStatistics.replaceChildren(fragment);
  }

  /* ======================================
     Information Card
     ====================================== */

  function createInfoCard(title, description, iconName) {
    const card = createElement(
      "article",

      "dashboard-info-card",
    );

    const iconBox = createElement(
      "div",

      "dashboard-info-card-icon",
    );

    iconBox.append(createIcon(iconName));

    const content = createElement(
      "div",

      "dashboard-info-card-content",
    );

    content.append(
      createElement("h4", "", title),

      createElement("p", "", description),
    );

    card.append(
      iconBox,

      content,
    );

    return card;
  }

  /* ======================================
     Participants
     ====================================== */

  function renderParticipants(flow) {
    const participants = asArray(flow.participants);

    if (!participants.length) {
      showPlaceholder(
        elements.participants,

        "No participants were identified.",
      );

      return;
    }

    const fragment = document.createDocumentFragment();

    participants.forEach((participant) => {
      fragment.append(
        createInfoCard(
          participant.name || participant.participant_id || "Participant",

          formatLabel(
            participant.participant_type || "Integration Participant",
          ),

          "users",
        ),
      );
    });

    elements.participants.replaceChildren(fragment);
  }

  /* ======================================
     Integration Processes
     ====================================== */

  function renderProcesses(flow) {
    const processes = asArray(flow.processes);

    if (!processes.length) {
      showPlaceholder(
        elements.processes,

        "No integration processes were identified.",
      );

      return;
    }

    const fragment = document.createDocumentFragment();

    function appendProcess(process, isSubprocess = false, depth = 0) {
      const components = asArray(process.components);

      const subprocesses = asArray(process.subprocesses);

      const processType =
        process.is_exception_subprocess === true
          ? "Exception Subprocess"
          : isSubprocess
            ? "Subprocess"
            : "Integration Process";

      const description = [
        processType,

        `${components.length} direct component(s)`,

        `${subprocesses.length} nested subprocess(es)`,
      ];

      if (depth > 0) {
        description.push(`Nesting level ${depth}`);
      }

      fragment.append(
        createInfoCard(
          process.name ||
            process.subprocess_id ||
            process.process_id ||
            processType,

          description.join(" · "),

          process.is_exception_subprocess === true
            ? "triangle-alert"
            : isSubprocess
              ? "network"
              : "git-branch",
        ),
      );

      subprocesses.forEach((subprocess) => {
        appendProcess(
          subprocess,

          true,

          depth + 1,
        );
      });
    }

    processes.forEach((process) => {
      appendProcess(process);
    });

    elements.processes.replaceChildren(fragment);
  }

  /* ======================================
     Integration Adapters
     ====================================== */

  function renderAdapters(flow) {
    const adapters = asArray(flow.adapters);

    if (!adapters.length) {
      showPlaceholder(
        elements.adapters,

        "No integration adapters were identified.",
      );

      return;
    }

    const fragment = document.createDocumentFragment();

    adapters.forEach((adapter) => {
      const card = createElement(
        "article",

        "dashboard-adapter-card",
      );

      const header = createElement(
        "div",

        "dashboard-adapter-header",
      );

      const iconBox = createElement(
        "div",

        "dashboard-adapter-icon",
      );

      iconBox.append(createIcon("plug"));

      const title = createElement(
        "div",

        "dashboard-adapter-title",
      );

      title.append(
        createElement(
          "h4",

          "",

          adapter.adapter_type || adapter.name || "Adapter",
        ),
      );

      const direction = displayValue(
        adapter.direction,

        "Unknown",
      );

      const normalizedDirection = direction.toLowerCase();

      const directionClass =
        normalizedDirection === "sender"
          ? "dashboard-badge-sender"
          : normalizedDirection === "receiver"
            ? "dashboard-badge-receiver"
            : "";

      title.append(
        createBadge(
          formatLabel(direction),

          directionClass,
        ),
      );

      header.append(
        iconBox,

        title,
      );

      const details = createElement(
        "dl",

        "dashboard-adapter-details",
      );

      const fields = [
        ["Name", adapter.name],

        ["Transport", adapter.transport_protocol],

        ["Message Protocol", adapter.message_protocol],

        ["Authentication", adapter.authentication_type],

        ["Version", adapter.component_version],
      ];

      fields.forEach(([label, value]) => {
        const row = document.createElement("div");

        row.append(
          createElement("dt", "", label),

          createElement(
            "dd",

            "",

            displayValue(value),
          ),
        );

        details.append(row);
      });

      card.append(
        header,

        details,
      );

      fragment.append(card);
    });

    elements.adapters.replaceChildren(fragment);
  }

  /* ======================================
     Component Discovery
     ====================================== */

  function collectComponents(flow) {
    const components = [];

    const seen = new Set();

    function visitProcess(
      process,

      inheritedName = "",
    ) {
      const processName =
        process.name ||
        inheritedName ||
        process.subprocess_id ||
        process.process_id ||
        "Integration Process";

      asArray(process.components).forEach((component) => {
        const key = component.component_id;

        if (key && seen.has(key)) {
          return;
        }

        if (key) {
          seen.add(key);
        }

        components.push({
          component,

          processName,
        });
      });

      asArray(process.subprocesses).forEach((subprocess) => {
        visitProcess(
          subprocess,

          processName,
        );
      });
    }

    asArray(flow.processes).forEach((process) => {
      visitProcess(process);
    });

    return components;
  }

  /* ======================================
     Table Rendering
     ====================================== */

  function renderTable(
    tableBody,

    rows,

    columnCount,

    emptyMessage,
  ) {
    const fragment = document.createDocumentFragment();

    if (!rows.length) {
      const row = document.createElement("tr");

      const cell = createElement(
        "td",

        "dashboard-table-empty",

        emptyMessage,
      );

      cell.colSpan = columnCount;

      row.append(cell);

      fragment.append(row);
    } else {
      rows.forEach((values) => {
        const row = document.createElement("tr");

        values.forEach((value) => {
          const cell = document.createElement("td");

          if (value instanceof Node) {
            cell.append(value);
          } else {
            cell.textContent = displayValue(value);
          }

          row.append(cell);
        });

        fragment.append(row);
      });
    }

    tableBody.replaceChildren(fragment);
  }

  /* ======================================
     Integration Components
     ====================================== */

  function renderComponents() {
    const query = elements.componentSearch.value.trim().toLowerCase();

    const filtered = state.components.filter((item) => {
      const component = item.component;

      return [
        component.name,

        component.component_id,

        component.component_type,

        component.bpmn_type,

        component.category,

        item.processName,
      ]
        .filter((value) => typeof value === "string")
        .join(" ")
        .toLowerCase()
        .includes(query);
    });

    const rows = filtered.map(({ component, processName }) => [
      createElement(
        "span",

        "dashboard-table-primary",

        component.name || component.component_id || "Unnamed Component",
      ),

      formatLabel(component.component_type || component.bpmn_type),

      createBadge(
        formatLabel(component.category),

        "dashboard-badge-primary",
      ),

      processName,
    ]);

    renderTable(
      elements.componentTable,

      rows,

      4,

      query
        ? "No matching components."
        : "No integration components were identified.",
    );

    elements.componentEmpty.hidden = true;
  }

  /* ======================================
     Execution Graph Statistics
     ====================================== */

  function renderExecutionGraph(flow) {
    const graph = flow.execution_graph || {};

    const nodes = asArray(graph.nodes);

    const edges = asArray(graph.edges);

    const branchingLabel =
      graph.has_branches === true
        ? "Branching detected"
        : graph.has_branches === false
          ? "No branching detected"
          : "Branching unknown";

    const cyclesLabel =
      graph.has_cycles === true
        ? "Cycles detected"
        : graph.has_cycles === false
          ? "No cycles detected"
          : "Cycle information unavailable";

    elements.graphStatistics.replaceChildren(
      createBadge(
        `${nodes.length} Nodes`,

        "dashboard-badge-primary",
      ),

      createBadge(
        `${edges.length} Connections`,

        "dashboard-badge-violet",
      ),

      createBadge(branchingLabel),

      createBadge(
        cyclesLabel,

        graph.has_cycles === true ? "dashboard-badge-warning" : "",
      ),

      createBadge(
        `${asArray(graph.disconnected_node_ids).length} Disconnected`,

        asArray(graph.disconnected_node_ids).length
          ? "dashboard-badge-warning"
          : "",
      ),

      createBadge(`${graph.unresolved_reference_count ?? "—"} Unresolved`),
    );

    const nodeNames = new Map(
      nodes.map((node) => [node.node_id, node.name || node.node_id]),
    );

    const rows = edges.map((edge) => [
      nodeNames.get(edge.source_ref) || edge.source_ref,

      nodeNames.get(edge.target_ref) || edge.target_ref,

      formatLabel(edge.edge_type),
    ]);

    renderTable(
      elements.connectionTable,

      rows,

      3,

      "No graph connections were identified.",
    );

    drawExecutionGraph(graph);
  }

  /* ======================================
     SVG Element Creation
     ====================================== */

  function createSvgElement(
    tag,

    attributes = {},
  ) {
    const element = document.createElementNS(
      "http://www.w3.org/2000/svg",

      tag,
    );

    Object.entries(attributes).forEach(([key, value]) => {
      element.setAttribute(
        key,

        String(value),
      );
    });

    return element;
  }

  /* ======================================
     Execution Graph Layout
     ====================================== */

  function calculateGraphLayout(nodes, edges) {
    const nodeIds = new Set(nodes.map((node) => node.node_id));

    const incoming = new Map();

    const outgoing = new Map();

    const ranks = new Map();

    nodes.forEach((node) => {
      incoming.set(node.node_id, 0);

      outgoing.set(node.node_id, []);

      ranks.set(node.node_id, 0);
    });

    edges.forEach((edge) => {
      const type = String(edge.edge_type || "").toLowerCase();

      if (!type.includes("sequence") && !type.includes("message")) {
        return;
      }

      if (!nodeIds.has(edge.source_ref) || !nodeIds.has(edge.target_ref)) {
        return;
      }

      outgoing.get(edge.source_ref).push(edge.target_ref);

      incoming.set(
        edge.target_ref,

        incoming.get(edge.target_ref) + 1,
      );
    });

    const queue = nodes
      .filter((node) => incoming.get(node.node_id) === 0)
      .map((node) => node.node_id);

    const processed = new Set();

    for (let index = 0; index < queue.length; index++) {
      const source = queue[index];

      if (processed.has(source)) {
        continue;
      }

      processed.add(source);

      outgoing.get(source).forEach((target) => {
        ranks.set(
          target,

          Math.max(
            ranks.get(target),

            ranks.get(source) + 1,
          ),
        );

        incoming.set(
          target,

          incoming.get(target) - 1,
        );

        if (incoming.get(target) === 0) {
          queue.push(target);
        }
      });
    }

    /* Bounded fallback layout for cyclic nodes */

    let fallbackRank = ranks.size ? Math.max(...ranks.values()) + 1 : 0;

    let fallbackCount = 0;

    nodes.forEach((node) => {
      if (!processed.has(node.node_id)) {
        ranks.set(
          node.node_id,

          fallbackRank,
        );

        fallbackCount++;

        if (fallbackCount % 4 === 0) {
          fallbackRank++;
        }
      }
    });

    const columns = new Map();

    nodes.forEach((node) => {
      const rank = ranks.get(node.node_id);

      if (!columns.has(rank)) {
        columns.set(rank, []);
      }

      columns.get(rank).push(node);
    });

    const positions = new Map();

    const nodeWidth = 180;

    const nodeHeight = 68;

    const columnGap = 90;

    const rowGap = 38;

    const padding = 40;

    let width = 0;

    let height = 0;

    Array.from(columns.entries())
      .sort((a, b) => a[0] - b[0])
      .forEach(([rank, columnNodes]) => {
        columnNodes.forEach((node, rowIndex) => {
          const x = padding + rank * (nodeWidth + columnGap);

          const y = padding + rowIndex * (nodeHeight + rowGap);

          positions.set(node.node_id, {
            x,

            y,

            width: nodeWidth,

            height: nodeHeight,
          });

          width = Math.max(
            width,

            x + nodeWidth + padding,
          );

          height = Math.max(
            height,

            y + nodeHeight + padding,
          );
        });
      });

    return {
      positions,

      width: Math.max(width, 400),

      height: Math.max(height, 200),
    };
  }

  /* ======================================
     Graph Node Styling
     ====================================== */

  function getGraphNodeClass(node) {
    const type = String(node.node_type || "").toLowerCase();

    const base = "dashboard-graph-node";

    if (type.includes("start")) {
      return `${base} dashboard-graph-node-start`;
    }

    if (type.includes("end")) {
      return `${base} dashboard-graph-node-end`;
    }

    if (type.includes("gateway") || type.includes("router")) {
      return `${base} dashboard-graph-node-gateway`;
    }

    if (type.includes("participant")) {
      return `${base} dashboard-graph-node-participant`;
    }

    if (type.includes("process")) {
      return `${base} dashboard-graph-node-process`;
    }

    return base;
  }

  /* ======================================
     Draw Integration Execution Graph
     ====================================== */

  function drawExecutionGraph(graph) {
    const allNodes = asArray(graph.nodes);

    const allEdges = asArray(graph.edges);

    elements.graphViewport.replaceChildren();

    if (!allNodes.length) {
      showPlaceholder(
        elements.graphViewport,

        "No execution graph is available.",

        "network",
      );

      return;
    }

    const maximumPreviewNodes = 120;

    const maximumPreviewEdges = 300;

    const nodes = allNodes.slice(
      0,

      maximumPreviewNodes,
    );

    const visibleIds = new Set(nodes.map((node) => node.node_id));

    const edges = allEdges
      .filter(
        (edge) =>
          visibleIds.has(edge.source_ref) && visibleIds.has(edge.target_ref),
      )
      .slice(0, maximumPreviewEdges);

    if (nodes.length < allNodes.length || edges.length < allEdges.length) {
      elements.graphViewport.append(
        createElement(
          "p",

          "dashboard-panel-description",

          `Graph preview shows ${nodes.length} of ${allNodes.length} nodes and ${edges.length} of ${allEdges.length} connections. The full connection list is available below.`,
        ),
      );
    }

    const layout = calculateGraphLayout(
      nodes,

      edges,
    );

    const svg = createSvgElement("svg", {
      class: "dashboard-graph-canvas",

      width: layout.width,

      height: layout.height,

      viewBox: `0 0 ${layout.width} ${layout.height}`,

      role: "img",

      "aria-label": "Structural integration execution graph",
    });

    const title = createSvgElement("title");

    title.textContent = "SAP CPI Integration Execution Graph";

    svg.append(title);

    const definitions = createSvgElement("defs");

    const marker = createSvgElement("marker", {
      id: "dashboard-graph-arrow",

      markerWidth: 10,

      markerHeight: 10,

      refX: 8,

      refY: 3,

      orient: "auto",

      markerUnits: "userSpaceOnUse",
    });

    marker.append(
      createSvgElement("path", {
        d: "M0,0 L8,3 L0,6 Z",

        fill: "#94a3b8",
      }),
    );

    definitions.append(marker);

    svg.append(definitions);

    /* ======================================
       Draw Graph Connections
       ====================================== */

    edges.forEach((edge) => {
      const source = layout.positions.get(edge.source_ref);

      const target = layout.positions.get(edge.target_ref);

      if (!source || !target) {
        return;
      }

      const startX = source.x + source.width;

      const startY = source.y + source.height / 2;

      const endX = target.x;

      const endY = target.y + target.height / 2;

      const middleX = (startX + endX) / 2;

      let pathData;

      if (edge.source_ref === edge.target_ref) {
        pathData = [
          `M ${startX} ${startY}`,

          `C ${startX + 45} ${startY - 60}`,

          `${endX - 45} ${endY - 60}`,

          `${endX} ${endY}`,
        ].join(" ");
      } else {
        pathData = [
          `M ${startX} ${startY}`,

          `C ${middleX} ${startY}`,

          `${middleX} ${endY}`,

          `${endX} ${endY}`,
        ].join(" ");
      }

      let edgeClass = "dashboard-graph-edge";

      const edgeType = String(edge.edge_type || "").toLowerCase();

      if (edgeType.includes("message")) {
        edgeClass += " dashboard-graph-edge-message";
      } else if (edge.is_conditional) {
        edgeClass += " dashboard-graph-edge-conditional";
      } else if (
        edgeType.includes("association") ||
        edgeType.includes("containment")
      ) {
        edgeClass += " dashboard-graph-edge-association";
      }

      svg.append(
        createSvgElement("path", {
          d: pathData,

          class: edgeClass,

          "marker-end": "url(#dashboard-graph-arrow)",
        }),
      );
    });

    /* ======================================
       Draw Graph Nodes
       ====================================== */

    nodes.forEach((node) => {
      const position = layout.positions.get(node.node_id);

      if (!position) {
        return;
      }

      const group = createSvgElement("g");

      const fullName = displayValue(node.name || node.node_id);

      const shortName =
        fullName.length > 23 ? `${fullName.slice(0, 22)}…` : fullName;

      const tooltip = createSvgElement("title");

      tooltip.textContent = `${fullName} — ${formatLabel(node.node_type)}`;

      const rectangle = createSvgElement("rect", {
        x: position.x,

        y: position.y,

        width: position.width,

        height: position.height,

        rx: 12,

        class: getGraphNodeClass(node),
      });

      const name = createSvgElement("text", {
        x: position.x + position.width / 2,

        y: position.y + 27,

        "text-anchor": "middle",

        class: "dashboard-graph-node-text",
      });

      name.textContent = shortName;

      const type = createSvgElement("text", {
        x: position.x + position.width / 2,

        y: position.y + 47,

        "text-anchor": "middle",

        class: "dashboard-graph-node-type",
      });

      const nodeType = formatLabel(node.node_type);

      type.textContent =
        nodeType.length > 27 ? `${nodeType.slice(0, 26)}…` : nodeType;

      group.append(
        tooltip,

        rectangle,

        name,

        type,
      );

      svg.append(group);
    });

    elements.graphViewport.append(svg);
  }

  /* ======================================
     Supporting Resources
     ====================================== */

  function renderResources(flow) {
    const rows = asArray(flow.resources).map((resource) => [
      createElement(
        "span",

        "dashboard-table-primary",

        resource.file_name || "Unnamed Resource",
      ),

      formatLabel(resource.resource_type),

      formatBytes(resource.size_bytes),

      displayValue(asArray(resource.referenced_by).length),
    ]);

    renderTable(
      elements.resourceTable,

      rows,

      4,

      "No supporting resources were identified.",
    );
  }

  /* ======================================
     Externalized Parameters
     ====================================== */

  function renderParameters(flow) {
    const rows = asArray(flow.parameters).map((parameter) => [
      createElement(
        "span",

        "dashboard-table-primary",

        parameter.name,
      ),

      formatLabel(parameter.data_type),

      createBooleanBadge(parameter.has_configured_value),

      createBooleanBadge(parameter.has_default_value),

      parameter.is_sensitive === true
        ? createBadge(
            "Sensitive",

            "dashboard-badge-warning",
          )
        : parameter.is_sensitive === false
          ? createBadge("No")
          : createBadge("Unknown"),
    ]);

    renderTable(
      elements.parameterTable,

      rows,

      5,

      "No externalized parameters were identified.",
    );
  }

  /* ======================================
     Integration Warnings
     ====================================== */

  function renderWarnings(flow) {
    const warnings = asArray(flow.warnings);

    if (!warnings.length) {
      showPlaceholder(
        elements.warnings,

        "No analysis warnings were reported.",

        "shield-check",

        true,
      );

      return;
    }

    const fragment = document.createDocumentFragment();

    warnings.forEach((warning) => {
      const severity = String(warning.severity || "warning").toLowerCase();

      let variant = "";

      let iconName = "triangle-alert";

      if (severity === "info") {
        variant = "dashboard-warning-info";

        iconName = "info";
      } else if (severity === "error") {
        variant = "dashboard-warning-error";

        iconName = "circle-alert";
      }

      const card = createElement(
        "article",

        `dashboard-warning-card ${variant}`.trim(),
      );

      const content = createElement(
        "div",

        "dashboard-warning-content",
      );

      content.append(
        createElement(
          "h4",

          "",

          formatLabel(warning.code || "Analysis Warning"),
        ),

        createElement(
          "p",

          "",

          `Severity: ${formatLabel(severity)}`,
        ),
      );

      if (warning.element_id) {
        content.append(
          createElement(
            "p",

            "",

            `Related element: ${warning.element_id}`,
          ),
        );
      }

      card.append(
        createIcon(iconName),

        content,
      );

      fragment.append(card);
    });

    elements.warnings.replaceChildren(fragment);
  }

  /* ======================================
     Dashboard Tab Navigation
     ====================================== */

  function activateTab(
    tabId,

    focusTab = false,
  ) {
    state.activeTab = tabId;

    elements.tabs.forEach((tab) => {
      const active = tab.dataset.dashboardTab === tabId;

      tab.classList.toggle(
        "is-active",

        active,
      );

      tab.setAttribute(
        "aria-selected",

        active ? "true" : "false",
      );

      tab.tabIndex = active ? 0 : -1;

      const panel = document.getElementById(tab.getAttribute("aria-controls"));

      if (panel) {
        panel.hidden = !active;
      }

      if (active && focusTab) {
        tab.focus();
      }
    });
  }

  /* ======================================
     Tab Event Listeners
     ====================================== */

  elements.tabs.forEach((tab, index) => {
    tab.addEventListener("click", () => {
      activateTab(tab.dataset.dashboardTab);
    });

    tab.addEventListener("keydown", (event) => {
      let nextIndex;

      switch (event.key) {
        case "ArrowRight":
          nextIndex = (index + 1) % elements.tabs.length;

          break;

        case "ArrowLeft":
          nextIndex = (index - 1 + elements.tabs.length) % elements.tabs.length;

          break;

        case "Home":
          nextIndex = 0;

          break;

        case "End":
          nextIndex = elements.tabs.length - 1;

          break;

        default:
          return;
      }

      event.preventDefault();

      activateTab(
        elements.tabs[nextIndex].dataset.dashboardTab,

        true,
      );
    });
  });

  /* ======================================
     Dashboard Event Listeners
     ====================================== */

  elements.refreshButton.addEventListener(
    "click",

    () => loadAnalysis(true),
  );

  elements.retryButton.addEventListener(
    "click",

    () => loadAnalysis(true),
  );

  elements.flowSearch.addEventListener(
    "input",

    renderFlowList,
  );

  elements.componentSearch.addEventListener(
    "input",

    renderComponents,
  );

  /* ======================================
     Browser Navigation Recovery
     ====================================== */

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      loadAnalysis(true);
    }
  });

  /* ======================================
     Initial Dashboard Loading
     ====================================== */

  activateTab("overview");

  loadAnalysis();
}
