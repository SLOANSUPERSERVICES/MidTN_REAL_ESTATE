import React, { useState } from 'react';
import {
  Check,
  Copy,
  Download,
  ExternalLink,
  FileSpreadsheet,
  FileText,
  Lock,
  Mail,
  Map as MapIcon,
  Printer,
  Table2,
} from 'lucide-react';
import { DeliverableFormat, PlanTierConfig, ScoredDeal, ScoutBot } from '../types';
import { exportDealsToCsv, generateAudienceNewsletter } from '../lib/scoutEngine';
import { GisMapOverlay } from './GisMapOverlay';

interface Props {
  bot: ScoutBot;
  deals: ScoredDeal[];
  activeFormat: DeliverableFormat;
  onSelectFormat: (fmt: DeliverableFormat) => void;
  tier: PlanTierConfig;
  onOpenUpgrade: () => void;
}

const FORMAT_TABS: { id: DeliverableFormat; label: string; icon: React.ReactNode }[] = [
  { id: 'live_feed', label: 'Live Feed (Table)', icon: <Table2 size={15} /> },
  { id: 'csv_export', label: 'CSV Export', icon: <FileSpreadsheet size={15} /> },
  { id: 'deal_memo_pdf', label: 'Deal Memo (PDF)', icon: <FileText size={15} /> },
  { id: 'gis_map_overlay', label: 'GIS Map Overlay', icon: <MapIcon size={15} /> },
  { id: 'newsletter_brief', label: 'Audience Newsletter', icon: <Mail size={15} /> },
];

export const DeliverableViewer: React.FC<Props> = ({
  bot,
  deals,
  activeFormat,
  onSelectFormat,
  tier,
  onOpenUpgrade,
}) => {
  const [copied, setCopied] = useState(false);

  const isAllowed = (fmt: DeliverableFormat) => tier.allowedDeliverables.includes(fmt);

  const avgDiscount =
    deals.length > 0
      ? (deals.reduce((acc, d) => acc + d.compDeltaPct, 0) / deals.length).toFixed(1)
      : '0.0';
  const topScore = deals[0]?.dealScore ?? 0;
  const highCredCount = deals.filter((d) => d.credibility.startsWith('High')).length;

  const csvText = exportDealsToCsv(bot.name, deals);
  const newsletterMd = generateAudienceNewsletter(bot, deals);

  const handleDownloadCsv = () => {
    const blob = new Blob([csvText], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `${bot.name.toLowerCase().replace(/[^a-z0-9]+/g, '-')}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const handleCopy = async (text: string) => {
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  return (
    <div className="card">
      <div className="card-header no-print">
        <h2 className="card-title">Multi-Format Deliverable Output</h2>
        <div className="deliverable-tabs">
          {FORMAT_TABS.map((t) => {
            const locked = !isAllowed(t.id);
            return (
              <button
                key={t.id}
                className={`tab-btn ${activeFormat === t.id ? 'active' : ''} ${locked ? 'locked' : ''}`}
                onClick={() => (locked ? onOpenUpgrade() : onSelectFormat(t.id))}
                title={locked ? `Unlock ${t.label} on Pro Scout` : t.label}
              >
                {locked ? <Lock size={13} /> : t.icon}
                {t.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Summary KPI strip */}
      <div className="kpi-strip no-print">
        <div className="kpi-box">
          <div className="kpi-label">Matched Vetted Deals</div>
          <div className="kpi-value">{deals.length}</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-label">Avg. Comp Spread</div>
          <div className="kpi-value" style={{ color: '#6ee7b7' }}>
            {avgDiscount}%
          </div>
        </div>
        <div className="kpi-box">
          <div className="kpi-label">Top Deal Score</div>
          <div className="kpi-value">{topScore} / 100</div>
        </div>
        <div className="kpi-box">
          <div className="kpi-label">Verified Owner / Broker</div>
          <div className="kpi-value">
            {highCredCount} / {deals.length}
          </div>
        </div>
      </div>

      {/* 1. LIVE FEED */}
      {activeFormat === 'live_feed' && (
        <div style={{ overflowX: 'auto' }}>
          {deals.length === 0 ? (
            <p style={{ color: '#94a3b8', fontSize: 13 }}>
              No deals matched this bot’s current filters. Try widening the county selection or lowering Min Score.
            </p>
          ) : (
            <table className="data-table">
              <thead>
                <tr>
                  <th>Score</th>
                  <th>Property & Angle</th>
                  <th>County / Submarket</th>
                  <th>Asking Price</th>
                  <th>Ask vs. Comp $/SF</th>
                  <th>Cap %</th>
                  <th>Credibility & Source</th>
                </tr>
              </thead>
              <tbody>
                {deals.map((d) => (
                  <tr key={d.id}>
                    <td>
                      <span className={`score-badge ${d.dealScore >= 80 ? 'score-high' : 'score-mid'}`}>
                        {d.dealScore}
                      </span>
                    </td>
                    <td>
                      <div style={{ fontWeight: 700, marginBottom: 4 }}>
                        <a
                          href={d.listingUrl}
                          target="_blank"
                          rel="noreferrer"
                          style={{ color: '#f8fafc', textDecoration: 'none', display: 'inline-flex', gap: 5, alignItems: 'center' }}
                        >
                          {d.property} <ExternalLink size={12} color="#38bdf8" />
                        </a>
                      </div>
                      <div style={{ fontSize: 12, color: '#94a3b8', maxWidth: 370 }}>{d.thesis}</div>
                      <div style={{ fontSize: 11, color: '#a78bfa', marginTop: 4 }}>
                        Zoning: {d.zoningStr}
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{d.submarket}</div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{d.county}</div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 700 }}>${d.askingPrice.toLocaleString()}</div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{d.sqFt.toLocaleString()} SF</div>
                    </td>
                    <td>
                      <div>
                        ${d.askPerSqFt}/SF vs. ${d.compPerSqFt}/SF
                      </div>
                      <div className={d.compDeltaPct <= 0 ? 'delta-neg' : 'delta-pos'}>
                        {d.compDeltaPct}% vs. comp
                      </div>
                    </td>
                    <td style={{ fontWeight: 700 }}>{d.estCapRatePct}%</td>
                    <td>
                      <div style={{ fontSize: 12, fontWeight: 600, color: d.credibility.startsWith('High') ? '#6ee7b7' : '#fcd34d' }}>
                        {d.credibility}
                      </div>
                      <div style={{ fontSize: 11, color: '#94a3b8' }}>{d.source}</div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {/* 2. CSV EXPORT */}
      {activeFormat === 'csv_export' && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 10, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 13, color: '#94a3b8' }}>
              Ready for direct import into Notion Deal Pipeline, Excel, or MarketLeader CRM.
            </span>
            <div style={{ display: 'flex', gap: 8 }}>
              <button className="btn" onClick={() => handleCopy(csvText)}>
                {copied ? <Check size={14} /> : <Copy size={14} />}
                {copied ? 'Copied' : 'Copy CSV'}
              </button>
              <button className="btn success" onClick={handleDownloadCsv}>
                <Download size={14} /> Download .CSV
              </button>
            </div>
          </div>
          <pre className="code-preview">{csvText}</pre>
        </div>
      )}

      {/* 3. PRINTABLE DEAL MEMO PDF */}
      {activeFormat === 'deal_memo_pdf' && (
        <div>
          <div className="no-print" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
            <span style={{ fontSize: 13, color: '#94a3b8' }}>
              Institutional 1-page printable underwriting brief — click Print / Save PDF to export cleanly.
            </span>
            <button className="btn primary" onClick={() => window.print()}>
              <Printer size={14} /> Print / Save Deal Memo PDF
            </button>
          </div>

          <div className="memo-sheet">
            <div style={{ display: 'flex', justifyContent: 'space-between', borderBottom: '2px solid #0f172a', paddingBottom: 12, marginBottom: 18 }}>
              <div>
                <div style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.08em', color: '#0284c7' }}>
                  Middle Tennessee Commercial & Off-Market Underwriting Memo
                </div>
                <h2 style={{ margin: '4px 0 2px' }}>{bot.name}</h2>
                <div style={{ fontSize: 12, color: '#475569' }}>
                  Audience Focus: {bot.lexicon.nicheName} • Prepared by {bot.lexicon.brandSignature}
                </div>
              </div>
              <div style={{ textAlign: 'right', fontSize: 12, color: '#475569' }}>
                <div><strong>Date:</strong> {new Date().toISOString().slice(0, 10)}</div>
                <div><strong>Deals Vetted:</strong> {deals.length}</div>
                <div><strong>Avg Comp Delta:</strong> {avgDiscount}%</div>
              </div>
            </div>

            {deals.slice(0, 4).map((d, i) => (
              <div className="memo-deal" key={d.id}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 6 }}>
                  <h3 style={{ margin: 0, fontSize: 15 }}>
                    {i + 1}. {d.property}
                  </h3>
                  <strong style={{ color: '#059669' }}>Score: {d.dealScore}/100</strong>
                </div>
                <div style={{ fontSize: 12, color: '#334155', marginBottom: 8 }}>
                  <strong>{d.address}</strong> • {d.county} • {d.assetClass} • {d.source} ({d.credibility})
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8, fontSize: 12, marginBottom: 8 }}>
                  <div><strong>Ask:</strong> ${d.askingPrice.toLocaleString()}</div>
                  <div><strong>Size:</strong> {d.sqFt.toLocaleString()} SF</div>
                  <div><strong>$/SF vs Comp:</strong> ${d.askPerSqFt} ({d.compDeltaPct}%)</div>
                  <div><strong>Est. Yield:</strong> {d.estCapRatePct}%</div>
                </div>
                <div style={{ fontSize: 12.5, color: '#1e293b', lineHeight: 1.5 }}>
                  <strong>Underwriting Thesis:</strong> {d.thesis}
                </div>
                <div style={{ fontSize: 12, color: '#475569', marginTop: 4 }}>
                  <strong>Zoning / STR Check:</strong> {d.zoningStr}
                </div>
              </div>
            ))}

            <div style={{ borderTop: '1px solid #cbd5e1', paddingTop: 10, fontSize: 11, color: '#64748b', display: 'flex', justifyContent: 'space-between' }}>
              <span>{bot.lexicon.brandSignature}</span>
              <span>For confidential investor underwriting & market research only. Verify zoning independently with Metro Codes.</span>
            </div>
          </div>
        </div>
      )}

      {/* 4. GIS MAP OVERLAY */}
      {activeFormat === 'gis_map_overlay' && <GisMapOverlay deals={deals} />}

      {/* 5. AUDIENCE-TUNED NEWSLETTER */}
      {activeFormat === 'newsletter_brief' && (
        <div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 10, gap: 10, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 13, color: '#94a3b8' }}>
              Auto-tailored using <strong>{bot.lexicon.nicheName}</strong> target vocabulary with zero pushy CTAs.
            </span>
            <button className="btn primary" onClick={() => handleCopy(newsletterMd)}>
              {copied ? <Check size={14} /> : <Copy size={14} />}
              {copied ? 'Copied Markdown!' : 'Copy Newsletter Markdown'}
            </button>
          </div>
          <pre className="code-preview">{newsletterMd}</pre>
        </div>
      )}
    </div>
  );
};
