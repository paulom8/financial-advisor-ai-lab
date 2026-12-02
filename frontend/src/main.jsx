import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import AutomationPage from './AutomationPage.jsx';
import ClientFollowUpPage from './ClientFollowUpPage.jsx';
import EvaluationPage from './EvaluationPage.jsx';
import DocumentsPage from './DocumentsPage.jsx';
import GmailEnquiriesPage from './GmailEnquiriesPage.jsx';
import McpPage from './McpPage.jsx';
import './styles.css';

const path = window.location.pathname.replace(/\/+$/, '');
const pages = new Map([
  ['/automation', AutomationPage],
  ['/client-follow-up', ClientFollowUpPage],
  ['/documents', DocumentsPage],
  ['/evaluation', EvaluationPage],
  ['/gmail-enquiries', GmailEnquiriesPage],
  ['/mcp', McpPage],
]);
const Page = pages.get(path) ?? App;

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <Page />
  </React.StrictMode>,
);
