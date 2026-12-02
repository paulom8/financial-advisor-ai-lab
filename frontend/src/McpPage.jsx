import React, { useState } from 'react';
import { requestSavingsMcp, savingsMcpUrl } from './api.js';
import LabNav from './LabNav.jsx';

const amountFormat = new Intl.NumberFormat('en-AU', { style: 'currency', currency: 'AUD' });

function McpExchange({ exchange }) {
  return (
    <details className="mcp-exchange">
      <summary>Inspect MCP request and response</summary>
      <pre>{JSON.stringify(exchange, null, 2)}</pre>
    </details>
  );
}

export default function McpPage() {
  const [discovery, setDiscovery] = useState(null);
  const [call, setCall] = useState(null);
  const [pending, setPending] = useState(null);
  const [error, setError] = useState(null);

  async function discover() {
    setPending('discover');
    setDiscovery(null);
    setCall(null);
    setError(null);
    try {
      const exchange = await requestSavingsMcp('tools/list');
      const tools = exchange.response.result.tools;
      if (tools?.length !== 1 || tools[0]?.name !== 'get_largest_savings_target') {
        throw new Error('The local server did not advertise the expected lab tool.');
      }
      setDiscovery({ exchange, tool: tools[0] });
    } catch (err) {
      setError({ step: 'discover', message: err.message });
    } finally {
      setPending(null);
    }
  }

  async function runTool() {
    setPending('call');
    setCall(null);
    setError(null);
    try {
      const exchange = await requestSavingsMcp('tools/call', { name: discovery.tool.name, arguments: {} });
      const result = exchange.response.result;
      if (result.isError) {
        throw new Error(result.content?.find((block) => block.type === 'text')?.text || 'The tool could not complete the lookup.');
      }
      const output = result.structuredContent;
      if (!Array.isArray(output?.clients) || !output.clients.length ||
          typeof output.amount !== 'string' || !/^\d+\.\d{2}$/.test(output.amount) || output.currency !== 'AUD') {
        throw new Error('The tool returned an incomplete savings result.');
      }
      setCall({ exchange, output });
    } catch (err) {
      setError({ step: 'call', message: err.message });
    } finally {
      setPending(null);
    }
  }

  return (
    <main className="page-shell">
      <LabNav page="mcp" />
      <header className="page-header">
        <h1>Try MCP</h1>
        <p className="intro">This page is an MCP client. Ask the local server what it offers, then run its read-only lookup for the largest fictional savings target.</p>
      </header>

      <section className="panel evaluation-controls" aria-labelledby="mcp-discover">
        <h2 id="mcp-discover">1. Discover the tool</h2>
        <p>Send <code>tools/list</code> to <code>{savingsMcpUrl}</code>.</p>
        <button type="button" disabled={Boolean(pending)} onClick={discover}>
          {pending === 'discover' ? 'Connecting…' : 'Connect and discover'}
        </button>
        <div role="status">
          {discovery && <p><strong><code>{discovery.tool.name}</code></strong> · {discovery.tool.description}</p>}
        </div>
        {error?.step === 'discover' && <p className="error" role="alert">{error.message}</p>}
        {discovery && <McpExchange exchange={discovery.exchange} />}
      </section>

      <section className="panel evaluation-controls" aria-labelledby="mcp-call">
        <h2 id="mcp-call">2. Call the tool</h2>
        <p>Send <code>tools/call</code> with the discovered tool name and an empty set of arguments.</p>
        <button type="button" disabled={!discovery || Boolean(pending)} onClick={runTool}>
          {pending === 'call' ? 'Running…' : 'Run tool'}
        </button>
        <div role="status">
          {call && (
            <p><strong>{call.output.clients.join(', ')}</strong> · AUD {amountFormat.format(Number(call.output.amount))}</p>
          )}
        </div>
        {error?.step === 'call' && <p className="error" role="alert">{error.message}</p>}
        {call && <McpExchange exchange={call.exchange} />}
        <p className="privacy-note">Try it again after saving a different amount on a fictional <code>Test</code> record. Each call reads the current data from PostgreSQL.</p>
      </section>
    </main>
  );
}
