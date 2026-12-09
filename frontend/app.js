const form = document.querySelector("#upload-form");
const fileInput = document.querySelector("#pdf");
const pageStartInput = document.querySelector("#page-start");
const pageEndInput = document.querySelector("#page-end");
const uploadButton = document.querySelector("#upload-button");
const message = document.querySelector("#message");
const documentsBody = document.querySelector("#documents");
const queryForm = document.querySelector("#query-form");
const queryDocument = document.querySelector("#query-document");
const questionInput = document.querySelector("#question");
const queryButton = document.querySelector("#query-button");
const queryMessage = document.querySelector("#query-message");
const answer = document.querySelector("#answer");
const citations = document.querySelector("#citations");
const pollingJobs = new Set();

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!fileInput.files.length) return;

  uploadButton.disabled = true;
  message.classList.remove("error");
  message.textContent = "Uploading document...";

  try {
    const body = new FormData();
    body.append("file", fileInput.files[0]);
    if (pageStartInput.value) body.append("page_start", pageStartInput.value);
    if (pageEndInput.value) body.append("page_end", pageEndInput.value);
    const response = await fetch("/documents", { method: "POST", body });
    const result = await readJson(response);
    pollingJobs.add(result.document_id);
    message.textContent = result.page_start || result.page_end
      ? `Upload accepted. Processing pages ${result.page_start || 1} through ${result.page_end || "the end"}.`
      : "Upload accepted. Processing the complete PDF.";
    form.reset();
    await refreshDocuments();
    pollDocument(result.document_id);
  } catch (error) {
    showError(error);
  } finally {
    uploadButton.disabled = false;
  }
});

async function readJson(response) {
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.detail || "The request failed");
  }
  return data;
}

async function refreshDocuments() {
  const response = await fetch("/documents");
  const documents = await readJson(response);
  documentsBody.replaceChildren(...documents.map(createDocumentRow));
  refreshDocumentOptions(documents);
  for (const document of documents) {
    if (!["ready", "failed"].includes(document.status) && !pollingJobs.has(document.document_id)) {
      pollingJobs.add(document.document_id);
      pollDocument(document.document_id);
    }
  }
}

queryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  queryButton.disabled = true;
  queryMessage.classList.remove("error");
  queryMessage.textContent = "Searching and generating an answer...";
  answer.replaceChildren();
  citations.replaceChildren();

  try {
    const payload = { question: questionInput.value };
    if (queryDocument.value) payload.document_id = queryDocument.value;
    const response = await fetch("/query", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await readJson(response);
    queryMessage.textContent = `Used ${result.citations.length} relevant passage(s).`;
    answer.textContent = result.answer;
    for (const [index, citation] of result.citations.entries()) {
      const item = window.document.createElement("div");
      item.className = "citation";
      const label = window.document.createElement("strong");
      label.textContent = `[${index + 1}] ${citation.filename}, page ${citation.page}`;
      const passage = window.document.createElement("div");
      passage.textContent = citation.text;
      item.append(label, passage);
      citations.appendChild(item);
    }
  } catch (error) {
    queryMessage.classList.add("error");
    queryMessage.textContent = error instanceof Error ? error.message : "The query failed";
  } finally {
    queryButton.disabled = false;
  }
});

function refreshDocumentOptions(documents) {
  const selected = queryDocument.value;
  queryDocument.replaceChildren(new Option("All ready documents", ""));
  for (const document of documents.filter((item) => item.status === "ready")) {
    queryDocument.appendChild(
      new Option(document.filename, document.document_id),
    );
  }
  if ([...queryDocument.options].some((option) => option.value === selected)) {
    queryDocument.value = selected;
  }
}

function createDocumentRow(document) {
  const row = window.document.createElement("tr");
  const filenameCell = row.insertCell();
  const pagesCell = row.insertCell();
  const statusCell = row.insertCell();
  const chunksCell = row.insertCell();
  const actionsCell = row.insertCell();

  filenameCell.textContent = document.filename;
  pagesCell.textContent = document.page_start || document.page_end
    ? `${document.page_start || 1}-${document.page_end || "end"}`
    : "All";
  const badge = window.document.createElement("span");
  badge.className = `status ${document.status}`;
  badge.textContent = document.status;
  statusCell.appendChild(badge);
  chunksCell.textContent = String(document.chunks);
  if (["ready", "failed"].includes(document.status)) {
    const reprocess = window.document.createElement("button");
    reprocess.textContent = "Reprocess";
    reprocess.addEventListener("click", () => mutateDocument(
      `/documents/${document.document_id}/reprocess`,
      "POST",
      `Reprocessing ${document.filename}...`,
    ));
    const remove = window.document.createElement("button");
    remove.textContent = "Delete";
    remove.addEventListener("click", () => mutateDocument(
      `/documents/${document.document_id}`,
      "DELETE",
      `Deleting ${document.filename}...`,
    ));
    actionsCell.append(reprocess, remove);
  }

  if (document.status === "failed" && document.error) {
    filenameCell.title = document.error;
  }
  return row;
}

async function mutateDocument(url, method, pendingMessage) {
  message.classList.remove("error");
  message.textContent = pendingMessage;
  try {
    const response = await fetch(url, { method });
    if (!response.ok) {
      const result = await response.json();
      throw new Error(result.detail || "The document action failed");
    }
    await refreshDocuments();
    message.textContent = "Document action completed.";
  } catch (error) {
    showError(error);
  }
}

async function pollDocument(documentId) {
  while (pollingJobs.has(documentId)) {
    await new Promise((resolve) => window.setTimeout(resolve, 2000));
    try {
      const response = await fetch(`/documents/${documentId}`);
      const document = await readJson(response);
      await refreshDocuments();
      if (["ready", "failed"].includes(document.status)) {
        pollingJobs.delete(documentId);
        message.classList.toggle("error", document.status === "failed");
        message.textContent = document.status === "ready"
          ? `${document.filename} is ready with ${document.chunks} indexed chunks.`
          : `${document.filename} could not be processed: ${document.error}`;
      }
    } catch (error) {
      pollingJobs.delete(documentId);
      showError(error);
    }
  }
}

function showError(error) {
  message.classList.add("error");
  message.textContent = error instanceof Error ? error.message : "An unexpected error occurred";
}

refreshDocuments().catch(showError);
