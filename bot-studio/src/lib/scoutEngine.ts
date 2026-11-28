import { DealRecord, ScoredDeal, ScoutBot } from '../types';

const PRIME_CORRIDORS = [
  'downtown',
  'printers alley',
  'gulch',
  'midtown',
  '12 south',
  'east nashville',
  'wedgewood',
  'berry hill',
  'buchanan',
  'franklin',
  'brentwood',
  'cool springs',
];

const GROWTH_CORRIDORS = [
  'murfreesboro',
  'mt. juliet',
  'lebanon',
  'hendersonville',
  'gallatin',
  'spring hill',
  'columbia',
  'madison',
  'donelson',
  'nations',
  'west nashville',
];

export function scoreDeal(deal: DealRecord): ScoredDeal {
  const askPerSqFt = deal.sqFt > 0 ? Math.round(deal.askingPrice / deal.sqFt) : 0;
  const compDeltaPct =
    deal.compPerSqFt > 0 && askPerSqFt > 0
      ? Number((((askPerSqFt - deal.compPerSqFt) / deal.compPerSqFt) * 100).toFixed(1))
      : 0;

  let compDiscount = 3;
  if (compDeltaPct <= -20) compDiscount = 30;
  else if (compDeltaPct <= -14) compDiscount = 26;
  else if (compDeltaPct <= -8) compDiscount = 22;
  else if (compDeltaPct <= 0) compDiscount = 16;
  else if (compDeltaPct <= 8) compDiscount = 9;

  const locText = `${deal.county} ${deal.submarket}`.toLowerCase();
  let location = 15;
  if (PRIME_CORRIDORS.some((k) => locText.includes(k))) location = 25;
  else if (GROWTH_CORRIDORS.some((k) => locText.includes(k))) location = 21;
  else if (locText.includes('davidson') || locText.includes('williamson')) location = 22;

  let yieldUpside = 12;
  if (deal.estCapRatePct >= 8.0) yieldUpside = 25;
  else if (deal.estCapRatePct >= 7.0) yieldUpside = 22;
  else if (deal.estCapRatePct >= 6.0) yieldUpside = 18;
  if (
    deal.useCases.some(
      (u) => u === 'Repurpose Investment' || u === 'Short-Term Rental (STR)',
    )
  ) {
    yieldUpside = Math.min(25, yieldUpside + 3);
  }

  let credibility = 4;
  if (deal.credibility.startsWith('High')) credibility = 20;
  else if (deal.credibility.startsWith('Medium')) credibility = 13;

  const dealScore = compDiscount + location + yieldUpside + credibility;

  return {
    ...deal,
    askPerSqFt,
    compDeltaPct,
    dealScore,
    scoreBreakdown: {
      compDiscount,
      location,
      yieldUpside,
      credibility,
    },
  };
}

export function runScoutBot(bot: ScoutBot, pool: DealRecord[]): ScoredDeal[] {
  return pool
    .map(scoreDeal)
    .filter((d) => {
      const countyOk = bot.counties.length === 0 || bot.counties.includes(d.county);
      const assetOk = bot.assetClasses.length === 0 || bot.assetClasses.includes(d.assetClass);
      const useOk =
        bot.useCases.length === 0 || d.useCases.some((u) => bot.useCases.includes(u));
      const srcOk = bot.sources.length === 0 || bot.sources.includes(d.source);
      const credOk =
        bot.minCredibility === 'all' ||
        (bot.minCredibility === 'high_only' && d.credibility.startsWith('High')) ||
        (bot.minCredibility === 'high_and_medium' && !d.credibility.startsWith('Low'));
      const scoreOk = d.dealScore >= bot.minScore;
      return countyOk && assetOk && useOk && srcOk && credOk && scoreOk;
    })
    .sort((a, b) => b.dealScore - a.dealScore);
}

export function exportDealsToCsv(botName: string, deals: ScoredDeal[]): string {
  const headers = [
    'Deal_ID',
    'Property',
    'Address',
    'County',
    'Submarket',
    'Asset_Class',
    'Use_Cases',
    'Source',
    'Asking_Price',
    'Sq_Ft',
    'Ask_Per_SqFt',
    'Historical_Comp_SqFt',
    'Comp_Delta_Pct',
    'Est_Cap_Rate_Pct',
    'Deal_Score',
    'Credibility',
    'Zoning_STR',
    'Listing_URL',
    'Found_Date',
  ];

  const escape = (val: string | number) => {
    const str = String(val ?? '');
    if (str.includes(',') || str.includes('"') || str.includes('\n')) {
      return `"${str.replace(/"/g, '""')}"`;
    }
    return str;
  };

  const rows = deals.map((d) =>
    [
      d.id,
      d.property,
      d.address,
      d.county,
      d.submarket,
      d.assetClass,
      d.useCases.join(' | '),
      d.source,
      d.askingPrice,
      d.sqFt,
      d.askPerSqFt,
      d.compPerSqFt,
      `${d.compDeltaPct}%`,
      `${d.estCapRatePct}%`,
      d.dealScore,
      d.credibility,
      d.zoningStr,
      d.listingUrl,
      d.foundDate,
    ]
      .map(escape)
      .join(','),
  );

  return [`# Scout Bot Export: ${botName}`, headers.join(','), ...rows].join('\n');
}

export function generateAudienceNewsletter(bot: ScoutBot, deals: ScoredDeal[]): string {
  const topDeals = deals.slice(0, 3);
  const today = new Date().toISOString().slice(0, 10);
  const vocabList = bot.lexicon.targetWords.filter(Boolean);
  const leadFocus = vocabList.slice(0, 3).join(', ') || 'historical $/SF spreads and local zoning';

  const dealBlocks =
    topDeals.length === 0
      ? '_No listings met this bot’s strict score and credibility thresholds today._'
      : topDeals
          .map((d, idx) => {
            const priceStr = `$${d.askingPrice.toLocaleString()}`;
            return [
              `### ${idx + 1}. ${d.property}`,
              `- **Submarket:** ${d.submarket} (${d.county}) | **Score:** ${d.dealScore}/100`,
              `- **The Numbers:** ${priceStr} ($${d.askPerSqFt}/SF vs. $${d.compPerSqFt}/SF historical comp — **${d.compDeltaPct}%**) | Est. ${d.estCapRatePct}% yield`,
              `- **Zoning & Credibility:** ${d.zoningStr} | ${d.credibility}`,
              `- **Why It Pencils:** ${d.thesis}`,
            ].join('\n');
          })
          .join('\n\n');

  return `# ${bot.name} — Weekly Insider Brief
**Audience Focus:** ${bot.lexicon.nicheName}  
**Date:** ${today} | **Curated by:** ${bot.lexicon.brandSignature}

---

## One Middle Tennessee Signal Worth Watching
This week our automated scout filtered active pocket listings, local blogs, and commercial alerts specifically around **${leadFocus}**. Rather than broad national headlines, every property below was benchmarked directly against Middle Tennessee historical $/SF comps and screened for verified local credibility.

---

## Top ${topDeals.length} Vetted Opportunities This Week

${dealBlocks}

---

## Audience Underwriting Checklist
- Key lenses applied this issue: ${vocabList.map((w) => `\`${w}\``).join(' • ') || '`basis/SF` • `zoning check`'}
- Editorial filter active (zero sales hype — omitted: ${bot.lexicon.bannedWords.join(', ') || 'none'})

---

*If you want the raw comp sheet, parcel zoning notes, or direct broker OM on any of these—just hit reply.*  
*Interactive submarket benchmarks live inside the [Middle TN Real Estate Investor App](${bot.lexicon.investorAppUrl || '#'}).*

— ${bot.lexicon.brandSignature}`;
}
