/* ==========================================
   FlowDocs AI - SAP CPI Upload Controller
   ========================================== */

(() => {
  "use strict";

  /* ==========================================
     1. Application Initialization
     ========================================== */

  function initializeUpload() {
    const component = document.querySelector("[data-upload-component]");

    if (!component || component.dataset.initialized === "true") {
      return;
    }

    const getElement = (id) => component.querySelector(`#${id}`);

    /* ==========================================
       2. Configuration
       ========================================== */

    const config = Object.freeze({
      maxFileSize: Number(component.dataset.maxFileSize),

      uploadUrl: component.dataset.uploadUrl,

      statusUrl: component.dataset.statusUrl,

      deleteUrl: component.dataset.deleteUrl,

      csrfToken:
        document.querySelector('meta[name="csrf-token"]')?.content ||
        component.querySelector('input[name="csrf_token"]')?.value ||
        "",

      uploadTimeout: 120000,

      requestTimeout: 15000,

      toastDuration: 4000,

      modalClosingDuration: 200,

      toastClosingDuration: 250,
    });

    /* ==========================================
       3. DOM Elements
       ========================================== */

    const elements = {
      // Upload Form

      form: getElement("iflow-upload-form"),

      dropzone: getElement("upload-dropzone"),

      fileInput: getElement("iflow-file-input"),

      browseButton: getElement("upload-browse-btn"),

      // Selected File

      selectedFileName: getElement("selected-file-name"),

      selectedFileSize: getElement("selected-file-size"),

      removeButton: getElement("remove-selected-file"),

      changeButton: getElement("change-selected-file"),

      submitButton: getElement("upload-submit-btn"),

      // Processing

      processingMessage: getElement("upload-processing-message"),

      progress: getElement("upload-progress"),

      // Successful Upload

      successTitle: getElement("upload-success-title"),

      uploadedFileName: getElement("uploaded-file-name"),

      uploadedFileSize: getElement("uploaded-file-size"),

      exportType: getElement("uploaded-export-type"),

      deleteButton: getElement("delete-upload-btn"),

      replaceButton: getElement("replace-upload-btn"),

      // Integration Statistics

      iflows: getElement("upload-stat-iflows"),

      processes: getElement("upload-stat-processes"),

      participants: getElement("upload-stat-participants"),

      messageFlows: getElement("upload-stat-message-flows"),

      sequenceFlows: getElement("upload-stat-sequence-flows"),

      extractedFiles: getElement("upload-stat-files"),

      // Validation Information

      noWarnings: getElement("upload-no-warnings"),

      warnings: getElement("upload-warnings"),

      warningMessage: getElement("upload-warning-message"),

      expiryTime: getElement("upload-expiry-time"),

      // Error Interface

      errorTitle: getElement("upload-error-title"),

      errorMessage: getElement("upload-error-message"),

      retryButton: getElement("upload-retry-btn"),

      announcement: getElement("upload-announcement"),

      // Custom Delete Modal

      deleteModal: getElement("delete-confirmation-modal"),

      modalCloseButton: getElement("delete-modal-close"),

      modalCancelButton: getElement("delete-modal-cancel"),

      modalConfirmButton: getElement("delete-modal-confirm"),

      modalFileName: getElement("delete-modal-file-name"),

      modalFileSize: getElement("delete-modal-file-size"),

      modalExportType: getElement("delete-modal-export-type"),

      // Success Toast

      successToast: getElement("upload-success-toast"),

      toastTitle: getElement("upload-toast-title"),

      toastDescription: getElement("upload-toast-description"),

      toastCloseButton: getElement("upload-toast-close"),
    };

    const panels = [...component.querySelectorAll("[data-upload-state]")];

    /* ==========================================
       4. Configuration Validation
       ========================================== */

    const missingElements = Object.entries(elements)
      .filter(([, element]) => !element)
      .map(([name]) => name);

    if (missingElements.length > 0) {
      console.error(
        "Upload initialization failed. Missing elements:",
        missingElements,
      );

      return;
    }

    if (
      !Number.isSafeInteger(config.maxFileSize) ||
      config.maxFileSize <= 0 ||
      !config.csrfToken ||
      !config.uploadUrl ||
      !config.statusUrl ||
      !config.deleteUrl
    ) {
      elements.browseButton.disabled = true;

      console.error("Upload initialization failed: invalid configuration.");

      return;
    }

    const urls = [config.uploadUrl, config.statusUrl, config.deleteUrl];

    try {
      for (const url of urls) {
        if (
          new URL(url, window.location.href).origin !== window.location.origin
        ) {
          throw new Error("Invalid endpoint");
        }
      }
    } catch {
      elements.browseButton.disabled = true;

      console.error("Upload initialization failed: invalid endpoints.");

      return;
    }

    component.dataset.initialized = "true";

    /* ==========================================
       5. Internal State Management
       ========================================== */

    const state = {
      current: "idle",

      selectedFile: null,

      activeSummary: null,

      activeFileName: null,

      busy: false,

      dragCounter: 0,

      expiryTimer: null,

      retryAction: null,

      modalClosing: false,

      modalTimer: null,

      modalSummary: null,

      toastTimer: null,

      toastClosingTimer: null,
    };

    const STATE_NAMES = Object.freeze({
      IDLE: "idle",

      SELECTED: "selected",

      PROCESSING: "processing",

      SUCCESS: "success",

      ERROR: "error",
    });

    /* ==========================================
       6. Utility Functions
       ========================================== */

    function prefersReducedMotion() {
      return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }

    function formatFileSize(bytes) {
      if (!Number.isFinite(bytes) || bytes < 0) {
        return "Unavailable";
      }

      if (bytes === 0) {
        return "0 Bytes";
      }

      const units = ["Bytes", "KB", "MB", "GB"];

      const index = Math.min(
        Math.floor(Math.log(bytes) / Math.log(1024)),
        units.length - 1,
      );

      const value = bytes / Math.pow(1024, index);

      return `${Number(value.toFixed(2))} ${units[index]}`;
    }

    function formatNumber(value) {
      return new Intl.NumberFormat().format(value);
    }

    function formatExportType(type) {
      const exportTypes = {
        direct_iflow: "Direct iFlow",

        integration_package: "Integration Package",

        hybrid_export: "Hybrid Export",
      };

      return Object.hasOwn(exportTypes, type)
        ? exportTypes[type]
        : "SAP CPI Export";
    }

    function announce(message) {
      elements.announcement.textContent = message;
    }

    function clearDragState() {
      state.dragCounter = 0;

      elements.dropzone.classList.remove("is-dragging");
    }

    function clearSelectedFile() {
      state.selectedFile = null;

      elements.fileInput.value = "";

      elements.selectedFileName.textContent = "";

      elements.selectedFileSize.textContent = "";

      elements.submitButton.disabled = true;
    }

    function clearExpiryTimer() {
      if (state.expiryTimer !== null) {
        window.clearTimeout(state.expiryTimer);

        state.expiryTimer = null;
      }
    }

    function clearActiveUpload() {
      clearExpiryTimer();

      state.activeSummary = null;

      state.activeFileName = null;

      elements.uploadedFileName.textContent = "SAP CPI Export";

      elements.uploadedFileSize.textContent = "";

      elements.exportType.textContent = "";

      elements.expiryTime.textContent = "";

      elements.expiryTime.removeAttribute("datetime");

      elements.warningMessage.textContent = "";

      elements.warnings.hidden = true;

      elements.noWarnings.hidden = true;

      [
        elements.iflows,
        elements.processes,
        elements.participants,
        elements.messageFlows,
        elements.sequenceFlows,
        elements.extractedFiles,
      ].forEach((element) => {
        element.textContent = "—";
      });
    }

    /* ==========================================
       7. Interface State Controller
       ========================================== */

    function showState(nextState, focus = true) {
      state.current = nextState;

      clearDragState();

      panels.forEach((panel) => {
        panel.hidden = panel.dataset.uploadState !== nextState;
      });

      component.dataset.currentState = nextState;

      if (!focus) {
        return;
      }

      const focusTargets = {
        idle: elements.browseButton,

        selected: elements.submitButton,

        success: elements.successTitle,

        error: elements.errorTitle,
      };

      const target = focusTargets[nextState];

      if (target) {
        target.focus();
      }
    }

    function setBusy(isBusy) {
      state.busy = isBusy;

      elements.form.setAttribute("aria-busy", String(isBusy));

      [
        elements.browseButton,
        elements.fileInput,
        elements.changeButton,
        elements.removeButton,
        elements.deleteButton,
        elements.replaceButton,
        elements.retryButton,
        elements.modalCloseButton,
        elements.modalCancelButton,
        elements.modalConfirmButton,
      ].forEach((element) => {
        element.disabled = isBusy;
      });

      elements.submitButton.disabled = isBusy || !state.selectedFile;
    }

    function showProcessing(message) {
      elements.processingMessage.textContent = message;

      elements.progress.removeAttribute("value");

      showState(STATE_NAMES.PROCESSING, false);

      announce(message);
    }

    /* ==========================================
       8. Error Management
       ========================================== */

    function showError(
      message,
      retryAction = returnToPreviousState,
      title = "Unable to Process Your File",
      focus = true,
    ) {
      state.retryAction = retryAction;

      elements.errorTitle.textContent = title;

      elements.errorMessage.textContent = message;

      showState(STATE_NAMES.ERROR, focus);

      announce(message);
    }

    function returnToPreviousState() {
      if (state.busy) {
        return;
      }

      if (state.selectedFile) {
        showState(STATE_NAMES.SELECTED);

        return;
      }

      if (state.activeSummary) {
        if (Date.parse(state.activeSummary.expires_at) <= Date.now()) {
          restoreUpload(true, true);

          return;
        }

        showState(STATE_NAMES.SUCCESS);

        scheduleExpiryCheck(state.activeSummary.expires_at);

        return;
      }

      showState(STATE_NAMES.IDLE);
    }

    function handleRetry() {
      if (state.busy) {
        return;
      }

      const action = state.retryAction;

      state.retryAction = null;

      elements.errorMessage.textContent = "";

      if (typeof action === "function") {
        action();

        return;
      }

      returnToPreviousState();
    }

    /* ==========================================
       9. Client-Side File Validation
       ========================================== */

    function validateFiles(files) {
      if (!files || files.length === 0) {
        return "Please select an SAP CPI ZIP file.";
      }

      if (files.length !== 1) {
        return "Only one ZIP file can be selected at a time.";
      }

      const file = files[0];

      if (!(file instanceof File)) {
        return "Please select a valid file.";
      }

      if (
        !file.name ||
        !file.name.toLowerCase().endsWith(".zip") ||
        file.name.length <= 4
      ) {
        return "Only ZIP files are supported.";
      }

      if (file.size === 0) {
        return "The selected ZIP file is empty.";
      }

      if (file.size > config.maxFileSize) {
        return (
          "The selected file exceeds the maximum " +
          `allowed size of ${formatFileSize(config.maxFileSize)}.`
        );
      }

      return null;
    }

    /* ==========================================
       10. File Selection and Preview
       ========================================== */

    function openFilePicker() {
      if (state.busy || elements.deleteModal.open) {
        return;
      }

      elements.fileInput.value = "";

      elements.fileInput.click();
    }

    function handleFileSelection(files) {
      if (
        state.busy ||
        elements.deleteModal.open ||
        !files ||
        files.length === 0
      ) {
        return;
      }

      const validationError = validateFiles(files);

      if (validationError) {
        elements.fileInput.value = "";

        showError(
          validationError,
          returnToPreviousState,
          "Invalid File Selection",
        );

        return;
      }

      const file = files[0];

      state.selectedFile = file;

      elements.selectedFileName.textContent = file.name;

      elements.selectedFileSize.textContent = formatFileSize(file.size);

      elements.submitButton.disabled = false;

      showState(STATE_NAMES.SELECTED);

      announce(
        `${file.name} selected. ` + `File size: ${formatFileSize(file.size)}.`,
      );
    }

    function removeSelectedFile() {
      if (state.busy) {
        return;
      }

      clearSelectedFile();

      returnToPreviousState();

      announce("Selected file removed.");
    }

    /* ==========================================
       11. Drag and Drop Management
       ========================================== */

    function isFileDrag(event) {
      return Array.from(event.dataTransfer?.types || []).includes("Files");
    }

    function handleDragEnter(event) {
      if (!isFileDrag(event)) {
        return;
      }

      event.preventDefault();

      if (state.busy || state.current !== STATE_NAMES.IDLE) {
        return;
      }

      state.dragCounter += 1;

      elements.dropzone.classList.add("is-dragging");
    }

    function handleDragOver(event) {
      if (!isFileDrag(event)) {
        return;
      }

      event.preventDefault();

      if (event.dataTransfer) {
        event.dataTransfer.dropEffect = state.busy ? "none" : "copy";
      }
    }

    function handleDragLeave(event) {
      event.preventDefault();

      state.dragCounter = Math.max(0, state.dragCounter - 1);

      if (state.dragCounter === 0) {
        clearDragState();
      }
    }

    function handleDrop(event) {
      event.preventDefault();

      clearDragState();

      if (state.busy || state.current !== STATE_NAMES.IDLE) {
        return;
      }

      const files = event.dataTransfer?.files;

      if (!files || files.length === 0) {
        showError("Please drop a valid ZIP file.");

        return;
      }

      handleFileSelection(files);
    }

    function preventBrowserFileNavigation(event) {
      if (isFileDrag(event)) {
        event.preventDefault();
      }
    }

    /* ==========================================
       12. API Request Management
       ========================================== */

    class UploadRequestError extends Error {
      constructor(message, code = "REQUEST_ERROR") {
        super(message);

        this.name = "UploadRequestError";

        this.code = code;
      }
    }

    async function requestAPI(url, method = "GET", body = null) {
      const controller = new AbortController();

      const timeoutDuration =
        method === "POST" ? config.uploadTimeout : config.requestTimeout;

      const timeout = window.setTimeout(() => {
        controller.abort();
      }, timeoutDuration);

      const headers = {
        Accept: "application/json",
      };

      if (method !== "GET") {
        headers["X-CSRFToken"] = config.csrfToken;
      }

      const options = {
        method,

        headers,

        credentials: "same-origin",

        mode: "same-origin",

        cache: "no-store",

        redirect: "error",

        signal: controller.signal,
      };

      if (body !== null) {
        options.body = body;
      }

      try {
        const response = await fetch(url, options);

        const contentType = response.headers.get("content-type") || "";

        if (!contentType.includes("application/json")) {
          if (response.status === 413) {
            throw new UploadRequestError(
              "The selected ZIP file exceeds the allowed size.",
              "FILE_TOO_LARGE",
            );
          }

          if (response.status === 429) {
            throw new UploadRequestError(
              "Upload limit reached. Please try again later.",
              "RATE_LIMIT_EXCEEDED",
            );
          }

          throw new UploadRequestError(
            "The server returned an unexpected response.",
            "INVALID_RESPONSE",
          );
        }

        let result;

        try {
          result = await response.json();
        } catch (error) {
          if (error.name === "AbortError") {
            throw error;
          }

          throw new UploadRequestError(
            "The server response could not be processed.",
            "INVALID_RESPONSE",
          );
        }

        if (!response.ok || result?.success !== true) {
          const message =
            typeof result?.error?.message === "string"
              ? result.error.message
              : "The request could not be completed.";

          const code =
            typeof result?.error?.code === "string"
              ? result.error.code
              : "REQUEST_ERROR";

          throw new UploadRequestError(message, code);
        }

        if (!result.data || typeof result.data !== "object") {
          throw new UploadRequestError(
            "The server returned incomplete information.",
            "INVALID_RESPONSE",
          );
        }

        return result.data;
      } catch (error) {
        if (error instanceof UploadRequestError) {
          throw error;
        }

        if (error.name === "AbortError") {
          throw new UploadRequestError(
            "The request timed out. Please try again.",
            "TIMEOUT",
          );
        }

        throw new UploadRequestError(
          "Unable to connect to the server. " + "Please check your connection.",
          "NETWORK_ERROR",
        );
      } finally {
        window.clearTimeout(timeout);
      }
    }

    /* ==========================================
       13. Upload Summary Validation
       ========================================== */

    function validateSummary(summary) {
      if (
        !summary ||
        typeof summary !== "object" ||
        typeof summary.export_type !== "string" ||
        typeof summary.expires_at !== "string" ||
        !Number.isFinite(Date.parse(summary.expires_at))
      ) {
        return false;
      }

      const counts = [
        summary.file_size_bytes,

        summary.integration_flows?.total,

        summary.statistics?.processes,

        summary.statistics?.participants,

        summary.statistics?.message_flows,

        summary.statistics?.sequence_flows,

        summary.extraction?.total_files,

        summary.validation?.warning_count,
      ];

      if (!counts.every((value) => Number.isSafeInteger(value) && value >= 0)) {
        return false;
      }

      if (
        summary.file_size_bytes === 0 ||
        summary.integration_flows.total === 0
      ) {
        return false;
      }

      if (typeof summary.validation.has_warnings !== "boolean") {
        return false;
      }

      return (
        summary.validation.has_warnings === summary.validation.warning_count > 0
      );
    }

    /* ==========================================
       14. Dynamic Integration Statistics
       ========================================== */

    function renderStatistics(summary) {
      elements.iflows.textContent = formatNumber(
        summary.integration_flows.total,
      );

      elements.processes.textContent = formatNumber(
        summary.statistics.processes,
      );

      elements.participants.textContent = formatNumber(
        summary.statistics.participants,
      );

      elements.messageFlows.textContent = formatNumber(
        summary.statistics.message_flows,
      );

      elements.sequenceFlows.textContent = formatNumber(
        summary.statistics.sequence_flows,
      );

      elements.extractedFiles.textContent = formatNumber(
        summary.extraction.total_files,
      );
    }

    /* ==========================================
       15. Validation Warning Management
       ========================================== */

    function renderWarnings(validation) {
      const count = validation.warning_count;

      elements.noWarnings.hidden = validation.has_warnings;

      elements.warnings.hidden = !validation.has_warnings;

      if (validation.has_warnings) {
        const label = count === 1 ? "warning" : "warnings";

        elements.warningMessage.textContent = `Validation completed with ${count} ${label}.`;
      } else {
        elements.warningMessage.textContent = "";
      }
    }

    /* ==========================================
       16. Workspace Expiration Management
       ========================================== */

    function renderExpiry(expiresAt) {
      const expiryDate = new Date(expiresAt);

      elements.expiryTime.dateTime = expiryDate.toISOString();

      elements.expiryTime.textContent = new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(expiryDate);

      scheduleExpiryCheck(expiresAt);
    }

    function isWorkspaceExpired() {
      if (!state.activeSummary) {
        return false;
      }

      return Date.parse(state.activeSummary.expires_at) <= Date.now();
    }

    function scheduleExpiryCheck(expiresAt) {
      clearExpiryTimer();

      const remaining = Date.parse(expiresAt) - Date.now();

      const delay = Math.min(Math.max(remaining + 1000, 5000), 2147483647);

      state.expiryTimer = window.setTimeout(() => {
        state.expiryTimer = null;

        if (!state.activeSummary) {
          return;
        }

        if (state.busy || state.current !== STATE_NAMES.SUCCESS) {
          return;
        }

        if (elements.deleteModal.open) {
          closeDeleteModalImmediately(false);
        }

        restoreUpload(false, true);
      }, delay);
    }

    /* ==========================================
       17. Successful Upload Rendering
       ========================================== */

    function renderSuccess(summary, filename = null, focus = true) {
      if (!validateSummary(summary)) {
        throw new UploadRequestError(
          "The server returned an invalid upload summary.",
          "INVALID_RESPONSE",
        );
      }

      clearSelectedFile();

      state.activeSummary = summary;

      state.activeFileName = filename;

      elements.uploadedFileName.textContent = filename || "SAP CPI Export";

      elements.uploadedFileSize.textContent = formatFileSize(
        summary.file_size_bytes,
      );

      elements.exportType.textContent = formatExportType(summary.export_type);

      renderStatistics(summary);

      renderWarnings(summary.validation);

      renderExpiry(summary.expires_at);

      showState(STATE_NAMES.SUCCESS, focus);

      announce(
        "Integration validated successfully. " +
          `${summary.integration_flows.total} ` +
          "integration flow(s) detected.",
      );
    }

    /* ==========================================
       18. API Error Handling
       ========================================== */

    function handleRequestError(error, retryAction, title, focus = true) {
      if (error instanceof UploadRequestError && error.code === "CSRF_ERROR") {
        showError(
          "Your security token has expired. " +
            "Select Try Again to refresh the page.",
          () => window.location.reload(),
          "Security Token Expired",
          focus,
        );

        return;
      }

      const message =
        error instanceof UploadRequestError
          ? error.message
          : "An unexpected error occurred. Please try again.";

      showError(message, retryAction, title, focus);
    }

    /* ==========================================
       19. Upload and Validate ZIP
       ========================================== */

    async function uploadFile(event) {
      event.preventDefault();

      if (
        state.busy ||
        state.current !== STATE_NAMES.SELECTED ||
        !state.selectedFile
      ) {
        return;
      }

      const file = state.selectedFile;

      const validationError = validateFiles([file]);

      if (validationError) {
        showError(validationError);

        return;
      }

      hideSuccessToastImmediately();

      const formData = new FormData();

      formData.append("file", file);

      setBusy(true);

      showProcessing("Uploading and validating your SAP CPI export.");

      try {
        const summary = await requestAPI(config.uploadUrl, "POST", formData);

        renderSuccess(summary, file.name);
      } catch (error) {
        const uncertainResult = [
          "TIMEOUT",
          "NETWORK_ERROR",
          "INVALID_RESPONSE",
        ].includes(error.code);

        handleRequestError(
          error,
          uncertainResult
            ? () => {
                clearSelectedFile();

                restoreUpload(true);
              }
            : returnToPreviousState,
          "Unable to Upload Your Integration",
        );
      } finally {
        setBusy(false);
      }
    }

    /* ==========================================
       20. Custom Delete Confirmation Modal
       ========================================== */

    function openDeleteModal() {
      if (
        state.busy ||
        state.modalClosing ||
        elements.deleteModal.open ||
        !state.activeSummary ||
        state.current !== STATE_NAMES.SUCCESS
      ) {
        return;
      }

      // Verify workspace expiration.

      if (isWorkspaceExpired()) {
        restoreUpload(true, true);

        return;
      }

      // Check native dialog support.

      if (typeof elements.deleteModal.showModal !== "function") {
        showError(
          "Your browser does not support this confirmation " +
            "dialog. Please use an updated browser.",
          returnToPreviousState,
          "Browser Not Supported",
        );

        return;
      }

      hideSuccessToastImmediately();

      state.modalSummary = state.activeSummary;

      // Populate dynamic file details.

      elements.modalFileName.textContent =
        state.activeFileName || "SAP CPI Export";

      elements.modalFileSize.textContent = formatFileSize(
        state.activeSummary.file_size_bytes,
      );

      elements.modalExportType.textContent = formatExportType(
        state.activeSummary.export_type,
      );

      // Reset animation state.

      elements.deleteModal.classList.remove("is-closing");

      elements.modalCloseButton.disabled = false;

      elements.modalCancelButton.disabled = false;

      elements.modalConfirmButton.disabled = false;

      try {
        elements.deleteModal.showModal();

        // Keep the non-destructive action focused.

        elements.modalCancelButton.focus({
          preventScroll: true,
        });
      } catch {
        state.modalSummary = null;

        showError(
          "The confirmation dialog could not be opened.",
          returnToPreviousState,
          "Unable to Open Confirmation",
        );
      }
    }

    /* ==========================================
       21. Modal Closing Management
       ========================================== */

    function clearModalTimer() {
      if (state.modalTimer !== null) {
        window.clearTimeout(state.modalTimer);

        state.modalTimer = null;
      }
    }

    function closeDeleteModalImmediately(restoreFocus = true) {
      clearModalTimer();

      state.modalClosing = false;

      state.modalSummary = null;

      elements.deleteModal.classList.remove("is-closing");

      if (elements.deleteModal.open) {
        elements.deleteModal.close();
      }

      // Clear temporary modal information.

      elements.modalFileName.textContent = "SAP CPI Export";

      elements.modalFileSize.textContent = "";

      elements.modalExportType.textContent = "";

      // Restore keyboard focus.

      if (
        restoreFocus &&
        !state.busy &&
        state.current === STATE_NAMES.SUCCESS
      ) {
        elements.deleteButton.focus({
          preventScroll: true,
        });
      }
    }

    function closeDeleteModal() {
      if (state.busy || state.modalClosing || !elements.deleteModal.open) {
        return;
      }

      state.modalClosing = true;

      if (prefersReducedMotion()) {
        closeDeleteModalImmediately();

        return;
      }

      elements.deleteModal.classList.add("is-closing");

      clearModalTimer();

      state.modalTimer = window.setTimeout(() => {
        closeDeleteModalImmediately();
      }, config.modalClosingDuration);
    }

    /* ==========================================
       22. Modal Outside Click and Escape
       ========================================== */

    function handleModalBackdropClick(event) {
      if (
        event.target !== elements.deleteModal ||
        state.busy ||
        state.modalClosing
      ) {
        return;
      }

      const rect = elements.deleteModal.getBoundingClientRect();

      const clickedOutside =
        event.clientX < rect.left ||
        event.clientX > rect.right ||
        event.clientY < rect.top ||
        event.clientY > rect.bottom;

      if (clickedOutside) {
        closeDeleteModal();
      }
    }

    function handleModalEscape(event) {
      // Prevent the default immediate dialog closure.

      event.preventDefault();

      if (!state.busy) {
        closeDeleteModal();
      }
    }

    /* ==========================================
       23. Success Toast Management
       ========================================== */

    function clearToastTimers() {
      if (state.toastTimer !== null) {
        window.clearTimeout(state.toastTimer);

        state.toastTimer = null;
      }

      if (state.toastClosingTimer !== null) {
        window.clearTimeout(state.toastClosingTimer);

        state.toastClosingTimer = null;
      }
    }

    function hideSuccessToastImmediately() {
      clearToastTimers();

      const toastHadFocus = elements.successToast.contains(
        document.activeElement,
      );

      elements.successToast.hidden = true;

      elements.successToast.classList.remove("is-closing");

      if (toastHadFocus && !state.busy && state.current === STATE_NAMES.IDLE) {
        elements.browseButton.focus({
          preventScroll: true,
        });
      }
    }

    function hideSuccessToast() {
      if (
        elements.successToast.hidden ||
        elements.successToast.classList.contains("is-closing")
      ) {
        return;
      }

      clearToastTimers();

      if (prefersReducedMotion()) {
        hideSuccessToastImmediately();

        return;
      }

      elements.successToast.classList.add("is-closing");

      state.toastClosingTimer = window.setTimeout(() => {
        hideSuccessToastImmediately();
      }, config.toastClosingDuration);
    }

    function showSuccessToast(
      title = "File deleted successfully",
      description = "Your uploaded integration has been removed.",
    ) {
      hideSuccessToastImmediately();

      elements.toastTitle.textContent = title;

      elements.toastDescription.textContent = description;

      elements.successToast.style.setProperty(
        "--toast-duration",
        `${config.toastDuration}ms`,
      );

      elements.successToast.classList.remove("is-closing");

      // Restart CSS animations.

      void elements.successToast.offsetWidth;

      elements.successToast.hidden = false;

      announce(`${title}. ${description}`);

      state.toastTimer = window.setTimeout(() => {
        hideSuccessToast();
      }, config.toastDuration);
    }

    /* ==========================================
       24. Confirm and Delete Uploaded Integration
       ========================================== */

    async function confirmDeleteUpload() {
      if (
        state.busy ||
        state.modalClosing ||
        !elements.deleteModal.open ||
        !state.activeSummary ||
        state.current !== STATE_NAMES.SUCCESS
      ) {
        return;
      }

      // Verify the active upload has not changed.

      if (state.modalSummary !== state.activeSummary || isWorkspaceExpired()) {
        closeDeleteModalImmediately(false);

        await restoreUpload(true, true);

        return;
      }

      // Prevent duplicate deletion requests.

      setBusy(true);

      clearExpiryTimer();

      // Close the modal before displaying processing.

      closeDeleteModalImmediately(false);

      showProcessing("Removing your temporary integration workspace.");

      try {
        const result = await requestAPI(config.deleteUrl, "DELETE");

        if (result.has_upload !== false) {
          throw new UploadRequestError(
            "The deletion could not be confirmed.",
            "INVALID_RESPONSE",
          );
        }

        // Clear application state only after confirmation.

        clearSelectedFile();

        clearActiveUpload();

        state.retryAction = null;

        setBusy(false);

        showState(STATE_NAMES.IDLE);

        // Display custom success notification.

        showSuccessToast(
          "File deleted successfully",
          "Your uploaded integration has been removed.",
        );
      } catch (error) {
        handleRequestError(
          error,
          () => restoreUpload(true),
          "Unable to Delete Your Upload",
        );
      } finally {
        setBusy(false);
      }
    }

    /* ==========================================
       25. Restore Existing Upload
       ========================================== */

    async function restoreUpload(focus = false, expiryCheck = false) {
      if (state.busy) {
        return;
      }

      if (elements.deleteModal.open) {
        closeDeleteModalImmediately(false);
      }

      setBusy(true);

      try {
        const result = await requestAPI(config.statusUrl, "GET");

        if (result.has_upload === true) {
          renderSuccess(result.summary, null, focus);

          return;
        }

        if (result.has_upload !== false) {
          throw new UploadRequestError(
            "The upload status could not be verified.",
            "INVALID_RESPONSE",
          );
        }

        clearSelectedFile();

        clearActiveUpload();

        setBusy(false);

        if (expiryCheck) {
          showError(
            "Your temporary workspace has expired " +
              "or is no longer available. " +
              "Please upload your ZIP file again.",
            returnToPreviousState,
            "Workspace Unavailable",
            focus,
          );

          return;
        }

        showState(STATE_NAMES.IDLE, focus);
      } catch (error) {
        handleRequestError(
          error,
          () => restoreUpload(true, expiryCheck),
          "Unable to Check Upload Status",
          focus,
        );
      } finally {
        setBusy(false);
      }
    }

    /* ==========================================
       26. Upload Event Listeners
       ========================================== */

    elements.browseButton.addEventListener("click", openFilePicker);

    elements.changeButton.addEventListener("click", openFilePicker);

    elements.replaceButton.addEventListener("click", openFilePicker);

    elements.fileInput.addEventListener("change", (event) => {
      handleFileSelection(event.target.files);
    });

    elements.removeButton.addEventListener("click", removeSelectedFile);

    elements.form.addEventListener("submit", uploadFile);

    elements.retryButton.addEventListener("click", handleRetry);

    /* ==========================================
       27. Custom Delete Modal Event Listeners
       ========================================== */

    // Open custom modal.

    elements.deleteButton.addEventListener("click", openDeleteModal);

    // Close using the X button.

    elements.modalCloseButton.addEventListener("click", closeDeleteModal);

    // Cancel deletion.

    elements.modalCancelButton.addEventListener("click", closeDeleteModal);

    // Confirm deletion.

    elements.modalConfirmButton.addEventListener("click", confirmDeleteUpload);

    // Close using the Escape key.

    elements.deleteModal.addEventListener("cancel", handleModalEscape);

    // Close by clicking outside the modal.

    elements.deleteModal.addEventListener("click", handleModalBackdropClick);

    /* ==========================================
       28. Success Toast Event Listeners
       ========================================== */

    elements.toastCloseButton.addEventListener("click", hideSuccessToast);

    /* ==========================================
       29. Drag and Drop Event Listeners
       ========================================== */

    elements.dropzone.addEventListener("dragenter", handleDragEnter);

    elements.dropzone.addEventListener("dragover", handleDragOver);

    elements.dropzone.addEventListener("dragleave", handleDragLeave);

    elements.dropzone.addEventListener("drop", handleDrop);

    // Prevent accidental browser navigation.

    window.addEventListener("dragover", preventBrowserFileNavigation);

    window.addEventListener("drop", preventBrowserFileNavigation);

    window.addEventListener("dragend", clearDragState);

    /* ==========================================
       30. Browser Session Management
       ========================================== */

    window.addEventListener("pageshow", (event) => {
      if (event.persisted && !state.busy && !state.selectedFile) {
        restoreUpload(false);
      }
    });

    document.addEventListener("visibilitychange", () => {
      if (
        document.visibilityState !== "visible" ||
        state.busy ||
        !state.activeSummary ||
        state.current !== STATE_NAMES.SUCCESS
      ) {
        return;
      }

      if (isWorkspaceExpired()) {
        if (elements.deleteModal.open) {
          closeDeleteModalImmediately(false);
        }

        restoreUpload(false, true);
      }
    });

    /* ==========================================
       31. Initial Application State
       ========================================== */

    clearSelectedFile();

    hideSuccessToastImmediately();

    showState(STATE_NAMES.IDLE, false);

    restoreUpload(false);
  }

  /* ==========================================
     32. DOM Ready
     ========================================== */

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeUpload, {
      once: true,
    });
  } else {
    initializeUpload();
  }
})();
