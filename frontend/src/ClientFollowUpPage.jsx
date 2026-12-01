import React, { useEffect, useState } from 'react';
import {
  addGoogleCalendarEvents, getGoogleConnection, googleConnectUrl, runClientFollowUp, saveGmailDraft,
} from './api.js';
import LabNav from './LabNav.jsx';

const prompt = "Find the three fictional clients with the highest savings targets. Check the calendar for three 30-minute appointments next Monday between 10 am and noon Sydney time. Draft an email to me with the clients and proposed times. If there aren't enough slots, show me what fits and ask how to handle the rest.";
const sydneyDate = new Intl.DateTimeFormat('en-AU', {
  timeZone: 'Australia/Sydney', year: 'numeric', month: 'numeric', day: 'numeric',
});
const displayDate = new Intl.DateTimeFormat('en-AU', { dateStyle: 'full', timeZone: 'UTC' });
const formatAmount = new Intl.NumberFormat('en-AU', { style: 'currency', currency: 'AUD' });

function nextMonday() {
  const parts = Object.fromEntries(sydneyDate.formatToParts(new Date()).map(({ type, value }) => [type, value]));
  const date = new Date(Date.UTC(Number(parts.year), Number(parts.month) - 1, Number(parts.day)));
  date.setUTCDate(date.getUTCDate() + ((8 - date.getUTCDay()) % 7 || 7));
  return date.toISOString().slice(0, 10);
}

export default function ClientFollowUpPage() {
  const [conflict, setConflict] = useState(false);
  const [google, setGoogle] = useState(null);
  const [useGoogle, setUseGoogle] = useState(false);
  const [connectionError, setConnectionError] = useState(
    new URLSearchParams(window.location.search).get('google') === 'failed'
      ? 'Google sign-in did not finish. Check the account and grant both requested permissions.' : '',
  );
  const [run, setRun] = useState({ status: 'idle' });
  const running = run.status === 'running';

  useEffect(() => {
    let active = true;
    getGoogleConnection().then((connection) => {
      if (!active) return;
      setGoogle(connection);
      setUseGoogle(connection.connected);
    }).catch(() => {
      if (active) setConnectionError('Could not check the Google connection. The simulated calendar is available.');
    });
    return () => { active = false; };
  }, []);

  async function handleRun() {
    setRun({ status: 'running' });
    try {
      const result = await runClientFollowUp({ prompt, monday: nextMonday(), conflict, use_google: useGoogle });
      setRun({ status: 'complete', result });
    } catch (error) {
      setRun({ status: 'error', message: error.message });
    }
  }

  return (
    <main className="page-shell">
      <LabNav page="client-follow-up" />
      <header className="page-header">
        <h1>Client follow-up agent</h1>
        <p className="intro">Rank fictional savings targets, propose times, and review an email draft.</p>
      </header>

      <section className="panel evaluation-controls" aria-label="Agent controls">
        <blockquote className="agent-request">{prompt}</blockquote>
        {google?.configured && (
          <p>{google.connected ? 'Google connected. ' : ''}<a href={googleConnectUrl}>{google.connected ? 'Reconnect Google' : 'Connect Gmail and Google Calendar'}</a></p>
        )}
        {google && !google.configured && <p>Set up Google OAuth to use Gmail Drafts and your live calendar.</p>}
        {connectionError && <p className="error" role="alert">{connectionError}</p>}
        {google?.connected && (
          <label className="agent-conflict">
            <input type="checkbox" checked={useGoogle} disabled={running} onChange={(event) => setUseGoogle(event.target.checked)} />
            Use my Google Calendar
          </label>
        )}
        {!useGoogle && <label className="agent-conflict">
          <input type="checkbox" checked={conflict} disabled={running} onChange={(event) => setConflict(event.target.checked)} />
          Block 11 am to noon in the demo calendar
        </label>}
        <button type="button" onClick={handleRun} disabled={running}>{running ? 'Running agent…' : 'Run Agent'}</button>
        <div role="status">{running && "Waiting for the agent's proposal."}</div>
        {run.status === 'error' && <p className="error" role="alert">{run.message}</p>}
      </section>

      {run.status === 'complete' && <AgentResult result={run.result} />}
    </main>
  );
}

function AgentResult({ result }) {
  const { appointments, calendar, draft, follow_up: followUp, trace } = result;
  return (
    <section className="panel agent-result" aria-label="Agent proposal" aria-live="polite">
      <h2>Proposed appointments</h2>
      <p>{displayDate.format(new Date(calendar.date))}, Sydney time</p>
      <div className="agent-table-wrapper">
        <table className="agent-table">
          <thead><tr><th scope="col">Client</th><th scope="col">Goal</th><th scope="col">Target (AUD)</th><th scope="col">Proposed time</th></tr></thead>
          <tbody>
            {appointments.map(({ client, goal, amount, slot }) => (
              <tr key={client}>
                <th scope="row">{client}</th>
                <td>{goal}</td>
                <td>{formatAmount.format(Number(amount))}</td>
                <td>{slot ? `${slot.start}–${slot.end}` : 'Time to be agreed'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {followUp && <p>{followUp}</p>}

      <h2>Email draft</h2>
      <p><strong>Subject</strong> {draft.subject}</p>
      <p className="agent-email-body">{draft.body}</p>
      {result.approval_id && <ApprovalControls approvalId={result.approval_id} hasSlots={appointments.some(({ slot }) => slot)} />}

      <h2>Tool calls</h2>
      <ol>
        {trace.map(({ tool, purpose, count }) => (
          <li key={tool}>
            <code>{tool}</code> · {purpose}. Returned {count} {tool === 'get_calendar_availability' ? 'slots' : 'clients'}.
          </li>
        ))}
      </ol>
    </section>
  );
}

function ApprovalControls({ approvalId, hasSlots }) {
  const [busy, setBusy] = useState('');
  const [draftSaved, setDraftSaved] = useState(false);
  const [events, setEvents] = useState([]);
  const [error, setError] = useState('');

  async function approve(action) {
    setBusy(action);
    setError('');
    try {
      if (action === 'draft') {
        await saveGmailDraft(approvalId);
        setDraftSaved(true);
      } else {
        const result = await addGoogleCalendarEvents(approvalId);
        setEvents(result.events);
      }
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy('');
    }
  }

  return (
    <div className="evaluation-controls">
      <div className="agent-actions">
        <button type="button" disabled={Boolean(busy) || draftSaved} onClick={() => approve('draft')}>
          {busy === 'draft' ? 'Saving draft…' : 'Save to Gmail Drafts'}
        </button>
        <button type="button" disabled={Boolean(busy) || events.length > 0 || !hasSlots} onClick={() => approve('calendar')}>
          {busy === 'calendar' ? 'Adding appointments…' : 'Add to Google Calendar'}
        </button>
      </div>
      {draftSaved && <p role="status">Draft saved. <a href="https://mail.google.com/mail/#drafts" target="_blank" rel="noreferrer">Open Gmail Drafts</a> to review and send it.</p>}
      {events.length > 0 && <p role="status">Added {events.length} private {events.length === 1 ? 'event' : 'events'} to Google Calendar.</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
  );
}
