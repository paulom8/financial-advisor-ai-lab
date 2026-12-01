import React, { useCallback, useEffect, useRef, useState } from 'react';
import { checkGmailEnquiries, getGoogleConnection, googleConnectUrl } from './api.js';
import LabNav from './LabNav.jsx';

const checkInterval = 30_000;
const emptyResults = { saved: 0, not_covered: 0, skipped: 0 };

export default function GmailEnquiriesPage() {
  const [connection, setConnection] = useState(null);
  const [watching, setWatching] = useState(false);
  const [checking, setChecking] = useState(false);
  const [totals, setTotals] = useState(emptyResults);
  const [lastChecked, setLastChecked] = useState(null);
  const [matched, setMatched] = useState(null);
  const [error, setError] = useState(() => (
    new URLSearchParams(window.location.search).get('google') === 'failed'
      ? 'Google sign-in did not finish. Reconnect and approve Gmail read access.' : ''
  ));
  const activeCheck = useRef(false);

  useEffect(() => {
    let active = true;
    getGoogleConnection().then((status) => {
      if (active) setConnection(status);
    }).catch(() => {
      if (active) setError('Could not check the Google connection. Refresh the page to retry.');
    });
    return () => { active = false; };
  }, []);

  const checkNow = useCallback(async () => {
    if (activeCheck.current) return;
    activeCheck.current = true;
    setChecking(true);
    setError('');
    try {
      const result = await checkGmailEnquiries();
      setMatched(result.matched);
      setTotals((previous) => ({
        saved: previous.saved + result.saved,
        not_covered: previous.not_covered + result.not_covered,
        skipped: previous.skipped + result.skipped,
      }));
      setLastChecked(new Date());
    } catch (failure) {
      setError(failure.message);
      setWatching(false);
    } finally {
      activeCheck.current = false;
      setChecking(false);
    }
  }, []);

  useEffect(() => {
    if (!watching) return undefined;
    let timer;
    let active = true;
    async function checkAgain() {
      await checkNow();
      if (active) timer = window.setTimeout(checkAgain, checkInterval);
    }
    void checkAgain();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [watching, checkNow]);

  return (
    <main className="page-shell">
      <LabNav page="gmail-enquiries" />
      <header className="page-header">
        <h1>Gmail enquiry replies</h1>
        <p className="intro">Use the fictional company documents to draft replies in your Gmail threads.</p>
      </header>

      <section className="panel evaluation-controls" aria-label="Gmail enquiry controls">
        <p>Use the <strong>Lab enquiry</strong> Gmail label on synthetic test messages. A Gmail filter can apply the label for website enquiries, and you can apply it yourself for any other test email.</p>
        {connection?.configured && (
          <p>{connection.can_read_mail ? 'Gmail connected. ' : ''}
            <a href={`${googleConnectUrl}?mail_replies=true`}>{connection.can_read_mail ? 'Reconnect Gmail' : 'Connect Gmail to read enquiries'}</a>
          </p>
        )}
        {connection && !connection.configured && <p>Set up Google OAuth to connect Gmail.</p>}
        {connection?.can_read_mail && (
          <>
            <div className="agent-actions">
              <button type="button" disabled={checking} onClick={checkNow}>{checking ? 'Checking Gmail…' : 'Check now'}</button>
              <button type="button" aria-pressed={watching} onClick={() => setWatching(!watching)}>
                {watching ? 'Stop automatic checks' : 'Start automatic checks'}
              </button>
            </div>
            {watching && <p>Checking every 30 seconds while this page is open.</p>}
          </>
        )}
        {lastChecked && (
          <p role="status">Last checked at {lastChecked.toLocaleTimeString()}. {matched ?? 0} labelled inbox messages found. This visit: {totals.saved} saved, {totals.not_covered} outside the documents, {totals.skipped} skipped.</p>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <a href="https://mail.google.com/mail/#drafts" target="_blank" rel="noreferrer">Open Gmail Drafts</a>
      </section>
    </main>
  );
}
