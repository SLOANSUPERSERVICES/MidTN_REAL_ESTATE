import React, { useState } from 'react';
import { ExternalLink, Layers, MapPin, ShieldCheck } from 'lucide-react';
import { ScoredDeal } from '../types';

interface Props {
  deals: ScoredDeal[];
}

// Bounding box for Middle Tennessee 6-county metro
const LAT_MIN = 35.75;
const LAT_MAX = 36.45;
const LNG_MIN = -87.05;
const LNG_MAX = -86.25;

function project(lat: number, lng: number) {
  const x = ((lng - LNG_MIN) / (LNG_MAX - LNG_MIN)) * 680 + 40;
  const y = ((LAT_MAX - lat) / (LAT_MAX - LAT_MIN)) * 420 + 30;
  return { x, y };
}

const COUNTY_CENTERS = [
  { name: 'Davidson (Nashville)', lat: 36.1627, lng: -86.7816, r: 58 },
  { name: 'Williamson (Franklin)', lat: 35.9251, lng: -86.8689, r: 44 },
  { name: 'Rutherford (Murfreesboro)', lat: 35.8456, lng: -86.3903, r: 46 },
  { name: 'Wilson (Mt. Juliet / Lebanon)', lat: 36.2081, lng: -86.3911, r: 42 },
  { name: 'Sumner (Gallatin / H-ville)', lat: 36.365, lng: -86.49, r: 44 },
];

export const GisMapOverlay: React.FC<Props> = ({ deals }) => {
  const [selectedId, setSelectedId] = useState<string>(deals[0]?.id ?? '');
  const [showCorridors, setShowCorridors] = useState(true);
  const [showZoningRings, setShowZoningRings] = useState(true);

  const selected = deals.find((d) => d.id === selectedId) ?? deals[0] ?? null;

  const i65Top = project(36.42, -86.72);
  const i65Mid = project(36.16, -86.78);
  const i65Bot = project(35.82, -86.87);

  const i40West = project(36.14, -87.02);
  const i40East = project(36.21, -86.29);

  const i24Nw = project(36.35, -86.95);
  const i24Se = project(35.81, -86.34);

  return (
    <div className="gis-layout">
      <div className="gis-canvas">
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            marginBottom: 10,
            flexWrap: 'wrap',
            gap: 8,
          }}
        >
          <span style={{ fontSize: 12, fontWeight: 700, color: '#e2e8f0', display: 'flex', gap: 6, alignItems: 'center' }}>
            <Layers size={14} color="#38bdf8" /> Middle Tennessee Commercial GIS Overlay ({deals.length} Parcels)
          </span>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              className={`chip ${showCorridors ? 'selected' : ''}`}
              onClick={() => setShowCorridors((v) => !v)}
            >
              Interstates (I-65 / I-40 / I-24)
            </button>
            <button
              className={`chip ${showZoningRings ? 'selected' : ''}`}
              onClick={() => setShowZoningRings((v) => !v)}
            >
              Submarket Demand Zones
            </button>
          </div>
        </div>

        <svg viewBox="0 0 760 480" style={{ width: '100%', height: 'auto', display: 'block' }}>
          {/* Grid */}
          {[80, 160, 240, 320, 400].map((y) => (
            <line key={y} x1="20" y1={y} x2="740" y2={y} stroke="#1e293b" strokeDasharray="4 4" />
          ))}
          {[140, 280, 420, 560, 700].map((x) => (
            <line key={x} x1={x} y1="20" x2={x} y2="460" stroke="#1e293b" strokeDasharray="4 4" />
          ))}

          {/* County demand rings */}
          {showZoningRings &&
            COUNTY_CENTERS.map((c) => {
              const p = project(c.lat, c.lng);
              return (
                <g key={c.name}>
                  <circle
                    cx={p.x}
                    cy={p.y}
                    r={c.r}
                    fill="rgba(56, 189, 248, 0.07)"
                    stroke="rgba(56, 189, 248, 0.25)"
                    strokeDasharray="3 3"
                  />
                  <text
                    x={p.x}
                    y={p.y + c.r + 14}
                    textAnchor="middle"
                    fill="#64748b"
                    fontSize="11"
                    fontWeight="600"
                  >
                    {c.name}
                  </text>
                </g>
              );
            })}

          {/* Major Interstates */}
          {showCorridors && (
            <g stroke="#334155" strokeWidth="2.4" fill="none" opacity="0.85">
              <polyline points={`${i65Top.x},${i65Top.y} ${i65Mid.x},${i65Mid.y} ${i65Bot.x},${i65Bot.y}`} />
              <polyline points={`${i40West.x},${i40West.y} ${i65Mid.x},${i65Mid.y} ${i40East.x},${i40East.y}`} />
              <polyline points={`${i24Nw.x},${i24Nw.y} ${i65Mid.x},${i65Mid.y} ${i24Se.x},${i24Se.y}`} />
            </g>
          )}

          {/* Deal Pins */}
          {deals.map((deal) => {
            const p = project(deal.lat, deal.lng);
            const isSelected = selected?.id === deal.id;
            const fill = deal.dealScore >= 80 ? '#10b981' : deal.dealScore >= 74 ? '#38bdf8' : '#f59e0b';
            return (
              <g
                key={deal.id}
                style={{ cursor: 'pointer' }}
                onClick={() => setSelectedId(deal.id)}
              >
                {isSelected && (
                  <circle cx={p.x} cy={p.y} r="19" fill={fill} opacity="0.24" />
                )}
                <circle
                  cx={p.x}
                  cy={p.y}
                  r={isSelected ? 11 : 8.5}
                  fill={fill}
                  stroke="#0b1120"
                  strokeWidth="2.5"
                />
                <text
                  x={p.x}
                  y={p.y - 14}
                  textAnchor="middle"
                  fill="#f8fafc"
                  fontSize="10.5"
                  fontWeight="700"
                >
                  {deal.id} ({deal.dealScore})
                </text>
              </g>
            );
          })}
        </svg>

        <div style={{ display: 'flex', gap: 16, fontSize: 11, color: '#94a3b8', marginTop: 6 }}>
          <span>● Green = Score 80+ (Newsletter Prime)</span>
          <span>● Blue = Score 74–79</span>
          <span>● Amber = Watchlist</span>
        </div>
      </div>

      {/* Parcel Inspector */}
      <div
        style={{
          background: '#182235',
          border: '1px solid #26334d',
          borderRadius: 12,
          padding: 16,
          display: 'flex',
          flexDirection: 'column',
          gap: 10,
        }}
      >
        {selected ? (
          <>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
              <div>
                <div style={{ fontSize: 11, color: '#38bdf8', fontWeight: 700 }}>{selected.id} • {selected.submarket}</div>
                <h3 style={{ margin: '4px 0 0', fontSize: 15 }}>{selected.property}</h3>
              </div>
              <span className={`score-badge ${selected.dealScore >= 80 ? 'score-high' : 'score-mid'}`}>
                {selected.dealScore}
              </span>
            </div>

            <div style={{ fontSize: 12, color: '#94a3b8', display: 'flex', alignItems: 'center', gap: 6 }}>
              <MapPin size={13} /> {selected.address} ({selected.lat.toFixed(4)}, {selected.lng.toFixed(4)})
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
              <div className="kpi-box">
                <div className="kpi-label">Asking Price</div>
                <div className="kpi-value" style={{ fontSize: 16 }}>
                  ${selected.askingPrice.toLocaleString()}
                </div>
              </div>
              <div className="kpi-box">
                <div className="kpi-label">Ask vs. Comp $/SF</div>
                <div className="kpi-value" style={{ fontSize: 16 }}>
                  ${selected.askPerSqFt}{' '}
                  <span className={selected.compDeltaPct <= 0 ? 'delta-neg' : 'delta-pos'} style={{ fontSize: 12 }}>
                    ({selected.compDeltaPct}%)
                  </span>
                </div>
              </div>
            </div>

            <div style={{ fontSize: 12, color: '#cbd5e1', lineHeight: 1.5 }}>
              <strong>Zoning / STR Check:</strong> {selected.zoningStr}
            </div>

            <div style={{ fontSize: 12, color: '#cbd5e1', lineHeight: 1.5 }}>
              <strong>Underwriting Angle:</strong> {selected.thesis}
            </div>

            <div style={{ fontSize: 12, color: '#6ee7b7', display: 'flex', alignItems: 'center', gap: 6 }}>
              <ShieldCheck size={14} /> {selected.credibility} — {selected.source}
            </div>

            <a
              href={selected.listingUrl}
              target="_blank"
              rel="noreferrer"
              className="btn"
              style={{ marginTop: 'auto', textDecoration: 'none' }}
            >
              <ExternalLink size={14} /> Open Source Listing
            </a>
          </>
        ) : (
          <p style={{ color: '#94a3b8', fontSize: 13 }}>Run a scout bot with matching deals to inspect parcels on the GIS map.</p>
        )}
      </div>
    </div>
  );
};
