const apiBaseUrl = import.meta.env?.VITE_API_URL?.trim() || 'http://localhost:8000';
export const savingsMcpUrl = `${apiBaseUrl.replace(/\/+$/, '')}/mcp/`;
const mcpVersion = '2026-07-28';
let nextMcpRequestId = 1;

export async function requestSavingsMcp(method, params = {}) {
  const request = {
    jsonrpc: '2.0',
    id: nextMcpRequestId++,
    method,
    params: {
      ...params,
      _meta: {
        'io.modelcontextprotocol/protocolVersion': mcpVersion,
        'io.modelcontextprotocol/clientCapabilities': {},
        'io.modelcontextprotocol/clientInfo': { name: 'Financial Advisor AI Lab page', version: '1.0.0' },
      },
    },
  };
  let response;
  try {
    response = await fetch(savingsMcpUrl, {
      method: 'POST',
      headers: {
        Accept: 'application/json, text/event-stream',
        'Content-Type': 'application/json',
        'MCP-Protocol-Version': mcpVersion,
        'Mcp-Method': method,
        ...(params.name ? { 'Mcp-Name': params.name } : {}),
      },
      body: JSON.stringify(request),
      signal: AbortSignal.timeout(15000),
    });
  } catch (error) {
    if (error.name === 'TimeoutError') throw new Error('The MCP request timed out. Try again.');
    throw new Error('Could not reach the local MCP server. Check that FastAPI is running.');
  }

  if (response.status === 404) {
    throw new Error('The MCP endpoint is unavailable. Install the updated backend requirements and restart FastAPI.');
  }
  const message = await response.json().catch(() => null);
  if (message?.error?.message) throw new Error(message.error.message);
  if (!response.ok) throw new Error(`The MCP server returned HTTP ${response.status}.`);
  if (message?.jsonrpc !== '2.0' || message.id !== request.id || !message.result) {
    throw new Error('The server did not return the expected MCP response.');
  }
  return { request, response: message };
}

async function postJson(path, payload, withCredentials = false) {
  let endpoint;
  try {
    const base = apiBaseUrl.replace(/\/+$/, '');
    endpoint = new URL(`${base}${path}`, globalThis.location?.origin);
  } catch {
    throw new Error('Check VITE_API_URL and restart Vite. The configured API address is invalid.');
  }

  let response;
  try {
    response = await fetch(endpoint, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      ...(withCredentials ? { credentials: 'include' } : {}),
    });
  } catch {
    throw new Error(`Could not reach ${endpoint.origin}. Check that FastAPI is running at that address and allows this page’s origin.`);
  }

  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    if (typeof detail === 'string') throw new Error(detail);
    throw new Error(`The API could not process the request (HTTP ${response.status}).`);
  }
  return data;
}

export async function askQuestion(question) {
  const data = await postJson('/api/ask', { question });
  if (typeof data?.answer !== 'string' || !data.answer.trim()) {
    throw new Error('The API returned a response without a text answer.');
  }
  if (typeof data?.database_function_used !== 'boolean') {
    throw new Error('The API response is missing database function status.');
  }
  return { answer: data.answer, databaseFunctionUsed: data.database_function_used };
}

export async function runEvaluation() {
  const data = await postJson('/api/evaluation', { run: true });
  if (typeof data?.model !== 'string' || !Array.isArray(data.cases) || data.cases.length !== 3) {
    throw new Error('The API returned an incomplete evaluation report.');
  }
  return data;
}

export async function sendSavingsTargetEmail() {
  const data = await postJson('/api/automation/savings-target-email', { send: true });
  if (!Array.isArray(data?.clients) || !data.clients.length ||
      typeof data.amount !== 'string' || !/^\d+(?:\.\d{1,2})?$/.test(data.amount)) {
    throw new Error('The API returned an incomplete email result. Check your inbox before retrying.');
  }
  return data;
}

export async function runClientFollowUp(request) {
  const data = await postJson('/api/client-follow-up', request, request.use_google);
  if (!Array.isArray(data?.appointments) || !Array.isArray(data?.trace) ||
      typeof data?.calendar?.date !== 'string' || typeof data?.draft?.body !== 'string' ||
      typeof data?.draft?.subject !== 'string') {
    throw new Error('The API returned an incomplete agent proposal.');
  }
  return data;
}

export const googleConnectUrl = `${apiBaseUrl.replace(/\/+$/, '')}/api/google/connect`;

export function checkGmailEnquiries() {
  return postJson('/api/gmail-enquiries/check', {}, true);
}

export async function getGoogleConnection() {
  const response = await fetch(`${apiBaseUrl.replace(/\/+$/, '')}/api/google/connection`, { credentials: 'include' });
  if (!response.ok) throw new Error('Could not check the Google connection.');
  return response.json();
}

export function saveGmailDraft(approvalId) {
  return postJson('/api/client-follow-up/gmail-draft', { approval_id: approvalId }, true);
}

export function addGoogleCalendarEvents(approvalId) {
  return postJson('/api/client-follow-up/calendar-events', { approval_id: approvalId }, true);
}

export async function askDocuments(question, retrieveOnly = false) {
  const data = await postJson(retrieveOnly ? '/api/documents/retrieve' : '/api/documents/ask', { question });
  if (!Array.isArray(data?.passages) || (!retrieveOnly && !['answered', 'not_covered', 'error'].includes(data.status))) {
    throw new Error('The API returned an incomplete document result.');
  }
  return data;
}

export async function compareDocumentSearch(question) {
  const data = await postJson('/api/documents/compare', { question });
  if (!Array.isArray(data?.keyword_passages) || !Array.isArray(data?.semantic_passages) ||
      !Array.isArray(data?.hybrid_passages) || typeof data?.embedding_model !== 'string') {
    throw new Error('The API returned an incomplete search comparison.');
  }
  return data;
}

export async function searchSavedVectors(question) {
  const data = await postJson('/api/documents/vector-search', { question });
  if (!Array.isArray(data?.passages) || typeof data?.embedding_model !== 'string') {
    throw new Error('The API returned an incomplete vector search result.');
  }
  return data;
}

export async function runRagEvaluation() {
  const data = await postJson('/api/documents/evaluate', {});
  if (!Array.isArray(data?.cases)) {
    throw new Error('The API returned an incomplete RAG evaluation.');
  }
  return data;
}
