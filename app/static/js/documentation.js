"use strict";

/* ==========================================
   FlowDocs AI - Documentation Frontend
   ========================================== */

document.addEventListener("DOMContentLoaded", () => {
  const panel = document.getElementById("documentation-panel");

  if (panel) {
    initializeDocumentation(panel);
  }
});

/* ==========================================
   Documentation Initialization
   ========================================== */

function initializeDocumentation(panel) {
  const elements = {
    actionButton: document.getElementById("documentation-action-btn"),
    actionLabel: document.getElementById("documentation-action-label"),
    csrfToken: document.getElementById("documentation-csrf-token"),

    status: document.getElementById("documentation-status"),
    loading: document.getElementById("documentation-loading"),
    error: document.getElementById("documentation-error"),
    errorMessage: document.getElementById("documentation-error-message"),

    preview: document.getElementById("documentation-preview"),
    previewTitle: document.getElementById("documentation-preview-title"),
    previewContent: document.getElementById("documentation-preview-content"),
    generatedAt: document.getElementById("documentation-generated-at"),
    closePreview: document.getElementById("documentation-close-preview"),

    flowSelector: document.getElementById("documentation-flow-selector"),
    flowSelect: document.getElementById("documentation-flow-select"),

    generalTab: document.getElementById("documentation-general-tab"),
    technicalTab: document.getElementById("documentation-technical-tab"),

    downloadPDF: document.getElementById("documentation-download-pdf"),
    pdfLabel: document.getElementById("documentation-pdf-label"),

    downloadDOCX: document.getElementById("documentation-download-docx"),
    docxLabel: document.getElementById("documentation-docx-label"),

    downloadStatus: document.getElementById("documentation-download-status"),

    consentDialog: document.getElementById("documentation-consent-dialog"),
    consentCheckbox: document.getElementById("documentation-consent-checkbox"),
    consentConfirm: document.getElementById("documentation-consent-confirm"),
    consentCancel: document.getElementById("documentation-consent-cancel"),
    dialogClose: document.getElementById("documentation-dialog-close"),
  };

  /* ======================================
     Validate Required Elements
     ====================================== */

  if (Object.values(elements).some((element) => !element)) {
    console.error("Documentation interface initialization failed.");
    return;
  }

  /* ======================================
     Application State
     ====================================== */

  const state = {
    busy: false,
    downloading: false,
    downloadFormat: null,
    action: "check",
    documentation: [],
    activeType: "general",
    timer: null,
    pollCount: 0,
    refreshPending: false,
  };

  /* ======================================
     Supported Download Formats
     ====================================== */

  const downloadFormats = {
    pdf: {
      url: panel.dataset.pdfUrl,

      mimetype: "application/pdf",

      filename: "FlowDocs_AI_Technical_Documentation.pdf",

      label: "PDF",

      signature: [0x25, 0x50, 0x44, 0x46, 0x2d],
    },

    docx: {
      url: panel.dataset.docxUrl,

      mimetype:
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",

      filename: "FlowDocs_AI_Technical_Documentation.docx",

      label: "DOCX",

      signature: [0x50, 0x4b, 0x03, 0x04],
    },
  };

  const MAX_DOWNLOAD_SIZE = 15 * 1024 * 1024;

  /* ======================================
     Generalized Explanation Titles
     ====================================== */

  const generalSectionTitles = {
    introduction: "Integration Introduction",
    purpose: "Integration Purpose",
    systems_involved: "Systems Involved",
    working_principle: "Working Principle",
    step_by_step_workflow: "Step-by-Step Workflow",
    data_handling: "Data Handling",
    decision_making: "Decision Making",
    data_transformation: "Data Transformation",
    error_handling: "Error Handling",
    business_use_cases: "Potential Business Use Cases",
    overall_summary: "Overall Summary",
  };

  /* ======================================
     Technical Documentation Titles
     ====================================== */

  const sectionTitles = {
    overview: "Integration Overview",
    architecture: "Integration Architecture",
    connectivity: "Connectivity and Adapters",
    message_processing: "Message Processing",
    routing: "Routing and Decision Logic",
    transformations: "Data Transformations",
    exception_handling: "Exception Handling",
    resources: "Supporting Resources",
    configuration: "Integration Configuration",
    security: "Security Considerations",
    limitations: "Limitations and Unknown Information",
  };

  /* ======================================
     Safe DOM Creation
     ====================================== */

  function createElement(tag, className = "", text = "") {
    const element = document.createElement(tag);

    if (className) {
      element.className = className;
    }

    element.textContent = typeof text === "string" ? text : "";

    return element;
  }

  /* ======================================
     IST Date and Time Formatting
     ====================================== */

  function formatIST(value) {
    const date = new Date(value);

    if (!value || Number.isNaN(date.getTime())) {
      return "";
    }

    const formatter = new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "long",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    });

    const formatted = formatter
      .format(date)
      .replace(/\b(am|pm)\b/gi, (value) => value.toUpperCase());

    return `${formatted} IST`;
  }

  /* ======================================
     Status and Error Feedback
     ====================================== */

  function showStatus(message, success = false) {
    elements.status.textContent = message;

    elements.status.classList.toggle("documentation-status-success", success);
  }

  function showError(message) {
    elements.errorMessage.textContent = message;
    elements.error.hidden = false;
  }

  function clearError() {
    elements.errorMessage.textContent = "";
    elements.error.hidden = true;
  }

  /* ======================================
     Download Feedback
     ====================================== */

  function showDownloadStatus(message, isError = false) {
    elements.downloadStatus.textContent = message;

    elements.downloadStatus.classList.toggle(
      "documentation-download-error",
      isError,
    );

    elements.downloadStatus.hidden = !message;
  }

  function clearDownloadStatus() {
    showDownloadStatus("");
  }

  /* ======================================
     Download Buttons Management
     ====================================== */

  function updateDownloadButtons() {
    const disabled =
      state.busy ||
      state.downloading ||
      state.action !== "view" ||
      !state.documentation.length ||
      elements.preview.hidden;

    elements.downloadPDF.disabled = disabled;

    elements.downloadDOCX.disabled = disabled;

    elements.pdfLabel.textContent =
      state.downloading && state.downloadFormat === "pdf"
        ? "Preparing PDF..."
        : "Download PDF";

    elements.docxLabel.textContent =
      state.downloading && state.downloadFormat === "docx"
        ? "Preparing DOCX..."
        : "Download DOCX";
  }

  /* ======================================
     Action Button Management
     ====================================== */

  function setAction(action) {
    state.action = action;

    const labels = {
      check: "Check Status",

      generate: "Generate Documentation",

      view: "View Documentation",

      pending: "Generating Documentation",

      disabled: "Documentation Unavailable",
    };

    elements.actionLabel.textContent = labels[action] || labels.check;

    elements.actionButton.disabled =
      state.busy ||
      state.downloading ||
      action === "disabled" ||
      action === "pending";

    updateDownloadButtons();
  }

  function setBusy(busy) {
    state.busy = busy;

    panel.setAttribute(
      "aria-busy",
      busy || state.downloading ? "true" : "false",
    );

    setAction(state.action);
  }

  function showLoading(visible) {
    elements.loading.hidden = !visible;
  }

  /* ======================================
     Reset Documentation Preview
     ====================================== */

  function resetPreview() {
    elements.preview.hidden = true;

    elements.previewContent.replaceChildren();

    elements.flowSelect.replaceChildren();

    elements.generatedAt.textContent = "";

    elements.flowSelector.hidden = true;

    state.documentation = [];

    clearDownloadStatus();

    updateDownloadButtons();
  }

  /* ======================================
     API Request Helper
     ====================================== */

  async function apiRequest(url, options = {}) {
    const headers = {
      Accept: "application/json",

      ...(options.headers || {}),
    };

    const response = await fetch(url, {
      ...options,
      headers,
      credentials: "same-origin",
      cache: "no-store",
    });

    const payload = await response.json().catch(() => null);

    if (!response.ok || !payload?.success) {
      const error = new Error(
        payload?.error?.message ||
          "Unable to complete the documentation request.",
      );

      error.code = payload?.error?.code;

      error.status = response.status;

      throw error;
    }

    return payload.data;
  }

  /* ======================================
     Stop Status Polling
     ====================================== */

  function stopPolling() {
    if (state.timer !== null) {
      window.clearTimeout(state.timer);

      state.timer = null;
    }
  }

  /* ======================================
     Schedule Status Polling
     ====================================== */

  function scheduleStatusCheck() {
    stopPolling();

    if (state.pollCount >= 36) {
      showLoading(false);

      setAction("check");

      showStatus(
        "Generation may still be running. Check its status before retrying.",
      );

      return;
    }

    state.pollCount++;

    state.timer = window.setTimeout(() => {
      state.timer = null;

      checkStatus();
    }, 5000);
  }

  /* ======================================
     Dashboard Refresh Synchronization
     ====================================== */

  function processPendingRefresh() {
    if (!state.refreshPending || state.busy || state.downloading) {
      return false;
    }

    state.refreshPending = false;

    state.pollCount = 0;

    stopPolling();

    resetPreview();

    setAction("check");

    checkStatus();

    return true;
  }

  /* ======================================
     Documentation Availability
     ====================================== */

  async function checkStatus() {
    if (state.busy || state.downloading) {
      return;
    }

    setBusy(true);

    clearError();

    try {
      const data = await apiRequest(panel.dataset.statusUrl);

      if (!data.has_upload || !data.analysis_available) {
        stopPolling();

        showLoading(false);

        resetPreview();

        setAction("disabled");

        showStatus("An active integration analysis is required.");

        return;
      }

      if (data.generating) {
        setAction("pending");

        showLoading(true);

        showStatus("Integration documentation generation is in progress.");

        scheduleStatusCheck();

        return;
      }

      stopPolling();

      state.pollCount = 0;

      showLoading(false);

      if (data.documentation_available) {
        setAction("view");

        showStatus(
          "Generalized explanation and technical documentation are available.",
          true,
        );

        return;
      }

      resetPreview();

      if (!data.gemini_enabled) {
        setAction("disabled");

        showStatus("AI documentation generation is currently unavailable.");

        return;
      }

      setAction("generate");

      showStatus("");
    } catch (error) {
      showLoading(false);

      setAction("check");

      showError(error.message || "Unable to check documentation availability.");
    } finally {
      setBusy(false);

      processPendingRefresh();
    }
  }

  /* ======================================
     Open Consent Dialog
     ====================================== */

  function openConsentDialog() {
    if (state.busy || state.downloading) {
      return;
    }

    clearError();

    elements.consentCheckbox.checked = false;

    elements.consentConfirm.disabled = true;

    if (typeof elements.consentDialog.showModal !== "function") {
      showError("Your browser does not support the consent dialog.");

      return;
    }

    elements.consentDialog.showModal();
  }

  function closeConsentDialog() {
    elements.consentCheckbox.checked = false;

    elements.consentConfirm.disabled = true;

    if (elements.consentDialog.open) {
      elements.consentDialog.close();
    }
  }

  /* ======================================
     Combined Documentation Generation
     ====================================== */

  async function generateDocumentation() {
    if (state.busy || state.downloading || !elements.consentCheckbox.checked) {
      return;
    }

    const csrfToken = elements.csrfToken.value;

    if (!csrfToken) {
      closeConsentDialog();

      showError("Request security token is unavailable. Refresh the page.");

      return;
    }

    closeConsentDialog();

    clearError();

    resetPreview();

    setBusy(true);

    showLoading(true);

    setAction("pending");

    showStatus(
      "Preparing generalized explanation and technical documentation...",
    );

    let checkAfterRequest = false;

    try {
      const data = await apiRequest(panel.dataset.generateUrl, {
        method: "POST",

        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": csrfToken,
        },

        body: JSON.stringify({
          consent: true,
        }),
      });

      renderDocumentation(data);

      setAction("view");

      showStatus("Integration documentation generated successfully.", true);
    } catch (error) {
      if (error.code === "GENERATION_IN_PROGRESS") {
        checkAfterRequest = true;
      } else {
        setAction("check");

        showError(
          error.message || "Unable to generate integration documentation.",
        );

        showStatus("Check documentation status before making another request.");
      }
    } finally {
      showLoading(false);

      setBusy(false);

      if (!processPendingRefresh() && checkAfterRequest) {
        state.pollCount = 0;

        checkStatus();
      }
    }
  }

  /* ======================================
     Retrieve Existing Documentation
     ====================================== */

  async function loadDocumentation() {
    if (state.busy || state.downloading) {
      return;
    }

    setBusy(true);

    clearError();

    clearDownloadStatus();

    try {
      const data = await apiRequest(panel.dataset.documentationUrl);

      renderDocumentation(data);

      showStatus("Integration documentation retrieved successfully.", true);

      setAction("view");
    } catch (error) {
      resetPreview();

      setAction("check");

      showError(
        error.message || "Unable to retrieve integration documentation.",
      );
    } finally {
      setBusy(false);

      processPendingRefresh();
    }
  }

  /* ======================================
     Documentation Type Management
     ====================================== */

  function setDocumentationType(type, render = true) {
    if (!["general", "technical"].includes(type)) {
      return;
    }

    state.activeType = type;

    const generalActive = type === "general";

    elements.generalTab.classList.toggle("is-active", generalActive);

    elements.technicalTab.classList.toggle("is-active", !generalActive);

    elements.generalTab.setAttribute("aria-selected", String(generalActive));

    elements.technicalTab.setAttribute("aria-selected", String(!generalActive));

    elements.generalTab.tabIndex = generalActive ? 0 : -1;

    elements.technicalTab.tabIndex = generalActive ? -1 : 0;

    elements.previewContent.setAttribute(
      "aria-labelledby",
      generalActive ? elements.generalTab.id : elements.technicalTab.id,
    );

    if (render && state.documentation.length) {
      renderSelectedFlow(Number(elements.flowSelect.value));
    }
  }

  /* ======================================
     Render Documentation Preview
     ====================================== */

  function renderDocumentation(data) {
    const flows = data?.documentation?.integration_flows;

    if (!Array.isArray(flows) || !flows.length) {
      throw new Error("No generated documentation is available.");
    }

    const invalidDocumentation = flows.some(
      (flow) =>
        !flow ||
        !Array.isArray(flow.general_explanation) ||
        flow.general_explanation.length !== 11 ||
        !Array.isArray(flow.sections) ||
        flow.sections.length !== 11,
    );

    if (invalidDocumentation) {
      throw new Error(
        "Combined documentation is incomplete. Please regenerate it.",
      );
    }

    state.documentation = flows;

    /* ==================================
       Populate Integration Flow Selector
       ================================== */

    const fragment = document.createDocumentFragment();

    flows.forEach((flow, index) => {
      const option = createElement(
        "option",
        "",
        flow.display_name || `Integration Flow ${index + 1}`,
      );

      option.value = String(index);

      fragment.append(option);
    });

    elements.flowSelect.replaceChildren(fragment);

    elements.flowSelector.hidden = flows.length <= 1;

    /* ==================================
       Display IST Timestamp
       ================================== */

    const generatedAt = formatIST(data.generated_at);

    elements.generatedAt.textContent = generatedAt
      ? `Generated on ${generatedAt}`
      : "";

    /* ==================================
       Default Preview
       ================================== */

    elements.flowSelect.value = "0";

    setDocumentationType("general", false);

    renderSelectedFlow(0);

    elements.preview.hidden = false;

    clearDownloadStatus();

    updateDownloadButtons();

    elements.previewTitle.focus();
  }

  /* ======================================
     Render Individual Integration Flow
     ====================================== */

  function renderSelectedFlow(index) {
    const flow = state.documentation[index];

    if (!flow) {
      elements.previewContent.replaceChildren();

      return;
    }

    const isGeneral = state.activeType === "general";

    const activeTitles = isGeneral ? generalSectionTitles : sectionTitles;

    const sections = isGeneral ? flow.general_explanation : flow.sections;

    const article = createElement(
      "article",
      `documentation-document documentation-document-${state.activeType}`,
    );

    /* ==================================
       Integration Flow Information
       ================================== */

    article.append(
      createElement(
        "h3",
        "documentation-document-title",
        flow.display_name || "Integration Flow",
      ),
    );

    article.append(
      createElement(
        "p",
        "documentation-document-version",
        flow.version ? `Version ${flow.version}` : "Version unavailable",
      ),
    );

    /* ==================================
       Documentation Sections
       ================================== */

    Object.keys(activeTitles).forEach((sectionType) => {
      const section = sections.find(
        (item) => item.section_type === sectionType,
      );

      if (!section) {
        return;
      }

      const sectionElement = createElement(
        "section",
        "documentation-document-section",
      );

      sectionElement.append(createElement("h4", "", activeTitles[sectionType]));

      const statements = Array.isArray(section.statements)
        ? section.statements
        : [];

      statements.forEach((statement) => {
        const statementElement = createElement(
          "div",
          "documentation-statement",
        );

        const classification = ["observed", "inferred", "unavailable"].includes(
          statement.classification,
        )
          ? statement.classification
          : "unavailable";

        const classificationLabel =
          classification.charAt(0).toUpperCase() + classification.slice(1);

        statementElement.append(
          createElement(
            "span",
            `documentation-classification documentation-classification-${classification}`,
            classificationLabel,
          ),

          createElement("p", "", statement.text),
        );

        sectionElement.append(statementElement);
      });

      article.append(sectionElement);
    });

    elements.previewContent.replaceChildren(article);
  }

  /* ======================================
     Validate Downloaded File
     ====================================== */

  async function validateDownloadedFile(blob, format) {
    if (!blob || blob.size <= 0) {
      throw new Error(`The generated ${format.label} document is empty.`);
    }

    if (blob.size > MAX_DOWNLOAD_SIZE) {
      throw new Error(
        `The generated ${format.label} document exceeds the permitted size.`,
      );
    }

    /* ==================================
       Validate File Signature
       ================================== */

    const signatureBuffer = await blob
      .slice(0, format.signature.length)
      .arrayBuffer();

    const signature = new Uint8Array(signatureBuffer);

    const validSignature =
      signature.length === format.signature.length &&
      format.signature.every((value, index) => signature[index] === value);

    if (!validSignature) {
      throw new Error(
        `The generated document is not a valid ${format.label} file.`,
      );
    }
  }

  /* ======================================
     Shared PDF and DOCX Download
     ====================================== */

  async function downloadDocumentation(formatType) {
    if (
      state.busy ||
      state.downloading ||
      state.action !== "view" ||
      !state.documentation.length ||
      elements.preview.hidden
    ) {
      return;
    }

    const format = downloadFormats[formatType];

    if (!format || !format.url) {
      showDownloadStatus("The requested download format is unavailable.", true);

      return;
    }

    /* ==================================
       Initialize Download State
       ================================== */

    state.downloading = true;

    state.downloadFormat = formatType;

    panel.setAttribute("aria-busy", "true");

    setAction(state.action);

    clearDownloadStatus();

    showDownloadStatus(
      `Preparing your combined documentation ${format.label}...`,
    );

    let objectURL = null;

    try {
      const response = await fetch(format.url, {
        method: "GET",

        headers: {
          Accept: format.mimetype,
        },

        credentials: "same-origin",

        cache: "no-store",
      });

      /* ==================================
         Validate Response Content Type
         ================================== */

      const contentType = (response.headers.get("Content-Type") || "")
        .split(";")[0]
        .trim()
        .toLowerCase();

      if (!response.ok || contentType !== format.mimetype) {
        const payload = await response.json().catch(() => null);

        throw new Error(
          payload?.error?.message ||
            `Unable to download documentation ${format.label}.`,
        );
      }

      /* ==================================
         Validate Response Size
         ================================== */

      const contentLength = Number(response.headers.get("Content-Length"));

      if (contentLength > MAX_DOWNLOAD_SIZE) {
        throw new Error(
          `The generated ${format.label} document exceeds the permitted size.`,
        );
      }

      /* ==================================
         Validate Downloaded File
         ================================== */

      const blob = await response.blob();

      await validateDownloadedFile(blob, format);

      /* ==================================
         Start Browser Download
         ================================== */

      objectURL = URL.createObjectURL(blob);

      const link = document.createElement("a");

      link.href = objectURL;

      link.download = format.filename;

      document.body.append(link);

      try {
        link.click();
      } finally {
        link.remove();
      }

      showDownloadStatus(
        `Combined documentation ${format.label} download started.`,
      );
    } catch (error) {
      showDownloadStatus(
        error.message || `Unable to download documentation ${format.label}.`,
        true,
      );
    } finally {
      /* ==================================
         Release Temporary Object URL
         ================================== */

      if (objectURL) {
        const urlToRelease = objectURL;

        window.setTimeout(() => {
          URL.revokeObjectURL(urlToRelease);
        }, 30000);
      }

      /* ==================================
         Restore Download Buttons
         ================================== */

      state.downloading = false;

      state.downloadFormat = null;

      panel.setAttribute("aria-busy", state.busy ? "true" : "false");

      setAction(state.action);

      processPendingRefresh();
    }
  }

  /* ======================================
     Accessible Tab Keyboard Navigation
     ====================================== */

  function handleTabKeyboard(event) {
    const supportedKeys = ["ArrowLeft", "ArrowRight", "Home", "End"];

    if (!supportedKeys.includes(event.key)) {
      return;
    }

    event.preventDefault();

    let nextType;

    if (event.key === "Home") {
      nextType = "general";
    } else if (event.key === "End") {
      nextType = "technical";
    } else {
      nextType = state.activeType === "general" ? "technical" : "general";
    }

    setDocumentationType(nextType);

    const activeTab =
      nextType === "general" ? elements.generalTab : elements.technicalTab;

    activeTab.focus();
  }

  /* ======================================
     Main Action Event Listener
     ====================================== */

  elements.actionButton.addEventListener("click", () => {
    if (state.busy || state.downloading) {
      return;
    }

    switch (state.action) {
      case "generate":
        openConsentDialog();
        break;

      case "view":
        loadDocumentation();
        break;

      case "check":
        state.pollCount = 0;

        checkStatus();
        break;
    }
  });

  /* ======================================
     Consent Event Listeners
     ====================================== */

  elements.consentCheckbox.addEventListener("change", () => {
    elements.consentConfirm.disabled = !elements.consentCheckbox.checked;
  });

  elements.consentConfirm.addEventListener("click", generateDocumentation);

  elements.consentCancel.addEventListener("click", closeConsentDialog);

  elements.dialogClose.addEventListener("click", closeConsentDialog);

  elements.consentDialog.addEventListener("close", () => {
    elements.consentCheckbox.checked = false;

    elements.consentConfirm.disabled = true;
  });

  /* ======================================
     Integration Flow Selection
     ====================================== */

  elements.flowSelect.addEventListener("change", () => {
    renderSelectedFlow(Number(elements.flowSelect.value));
  });

  /* ======================================
     Documentation Tab Events
     ====================================== */

  elements.generalTab.addEventListener("click", () => {
    setDocumentationType("general");
  });

  elements.technicalTab.addEventListener("click", () => {
    setDocumentationType("technical");
  });

  elements.generalTab.addEventListener("keydown", handleTabKeyboard);

  elements.technicalTab.addEventListener("keydown", handleTabKeyboard);

  /* ======================================
     PDF Download
     ====================================== */

  elements.downloadPDF.addEventListener("click", () => {
    downloadDocumentation("pdf");
  });

  /* ======================================
     DOCX Download
     ====================================== */

  elements.downloadDOCX.addEventListener("click", () => {
    downloadDocumentation("docx");
  });

  /* ======================================
     Close Documentation Preview
     ====================================== */

  elements.closePreview.addEventListener("click", () => {
    elements.preview.hidden = true;

    clearDownloadStatus();

    updateDownloadButtons();

    elements.actionButton.focus();
  });

  /* ======================================
     Browser Lifecycle Events
     ====================================== */

  window.addEventListener("pagehide", stopPolling);

  window.addEventListener("pageshow", (event) => {
    if (event.persisted) {
      resetPreview();

      checkStatus();
    }
  });

  /* ======================================
     Dashboard Refresh Synchronization
     ====================================== */

  document.addEventListener("flowdocs:dashboard-refreshed", () => {
    state.refreshPending = true;

    processPendingRefresh();
  });

  /* ======================================
     Initial Documentation Status
     ====================================== */

  checkStatus();
}
