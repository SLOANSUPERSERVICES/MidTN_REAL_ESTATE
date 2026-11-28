# PlanRutherford series — 41 weeks

A weekly post reading one page of the Rutherford County comprehensive plan and
translating it into what it means for buyers and investors.

**Source:** [PlanRutherford Comprehensive Plan](https://rutherfordcountytn.gov/vertical/sites/%7B0DE57B3C-95FA-46CF-BF78-CE4E5703EB9C%7D/uploads/PlanRutherford_Comp_Plan_Final.pdf)
— 50 pages, adopted by the Rutherford County Planning Commission, prepared with GNRC.

41 of the 50 pages carry enough substance to anchor a post. The other nine are
covers, dividers and full-bleed images.

---

## Why this series works

The plan is the county writing down, in advance, what it intends to allow, where
it intends to put infrastructure, and on what horizon. It is free, it is public,
and essentially nobody in the local market reads it.

One page a week for most of a year gives you a content engine that costs nothing
to source, cannot be scooped (the document is already published), and compounds —
by month three a reader has a working model of how the county thinks.

---

## On using the plan's maps

Quote the text, cite the page, link the PDF. For the maps, **rebuild them rather
than reproduce them.** Every map in the document was made from GIS layers the
county and city publish live, and all of them are queryable today:

| Plan map | Rebuild from | Features |
|---|---|---:|
| p13 Existing Land Use | `CountyLandUseCategories_Dissolved` | 5,695 |
| p18 Environmental Features | `Flood_Hazard_Zones`, `Rutherford_County_Septic_Soils` | 1,650 / 34,529 |
| p20 Transportation Facilities | `Road_Centerlines_WFL1` | 26,590 |
| p21 Water Resources | `MWRDSewer`, `Stream_Order` | 55,704 / 308,198 |
| p34 Suitability | `Potential_Development_Areas` | 7,965 |
| p35 Transportation Priorities | `2040MTP` layers 1–3 | 269 |

All on `services5.arcgis.com/A5C0MR9xfkxVRwat`, all CORS-open, no key required.

Three reasons this is the better path. It avoids any question about
republishing another organisation's graphics. The rebuilt map is **current**
rather than frozen at publication — the plan's snapshot ages, yours does not.
And an interactive map a reader can pan and click is a better product than a
flat image.

**Keep the plan's own categories and filters.** Same legend, same breakdowns.
The post then writes itself: *here is the county's map, here is the same map
today, here is what changed.*

---

## The calendar

| Wk | Page | Title | Angle | Map |
|---:|---:|---|---|---|
| 1 | p6 | **What a comprehensive plan actually controls** | It supersedes the 2011 plan and governs only unincorporated county. If you buy inside a city's urban growth boundary, two governments have a say. Where the line falls changes who you negotiate with. | — |
| 2 | p7 | **Advisory, not binding — and why that matters more** | The plan gives advisory recommendations. It is not zoning. Investors who treat it as law misprice risk; investors who ignore it miss the direction of travel. | — |
| 3 | p9 | **Why growth landed here: land, water, and the interstate** | The county's growth is rooted in fertile land and water. Those same features now decide what can be built where — perc rates and karst are underwriting inputs, not scenery. | — |
| 4 | p10 | **The timeline that built the market** | MTSU, Sewart Air Force Base, the first hospital, Sky Harbor. Each institution anchored a submarket that still trades at a premium. Institutional anchors are durable. | — |
| 5 | p12 | **The planning area: which acres the county actually controls** | Only the unincorporated acres outside Eagleville, LaVergne, Murfreesboro and Smyrna. Knowing which authority governs your parcel is step one of any entitlement budget. | — |
| 6 | p13 | **Existing land use: reading the map before the listing** | Generalized land use shows what is actually there versus what is zoned. The gap between the two is where rezoning cases come from. | LandUse |
| 7 | p14 | **Demographics as demand: who is actually here** | 36% minority, 18% school-aged, 11% seniors, 10% families in poverty. Each cohort implies a different housing product. Build for the population you have. | — |
| 8 | p15 | **Permits, household size and the housing math** | Average household size 2.77 and a consistent upward permit trend. Permit velocity is the leading indicator of where rooftops — and retail — arrive next. | — |
| 9 | p16 | **208,000 jobs and a 2.6% unemployment rate** | 38% professional services, 33% industrial and logistics, 18% retail and hospitality. Job mix determines rent depth and which asset class holds up in a downturn. | — |
| 10 | p17 | **From corn and cotton to logistics** | The agricultural history is why large contiguous parcels still exist near the interstate. Those are the assemblage opportunities. | — |
| 11 | p18 | **Sinkholes, karst and flood risk: the gates nobody prices** | Karst topography, steep slopes, impaired waters, impervious surface gained. These kill deals in diligence. Check them before the offer, not after. | Environment |
| 12 | p19 | **Schools and services as a value driver** | Rutherford County Schools drives household location decisions more than almost any other factor. School zone boundaries move property values. | — |
| 13 | p20 | **55 centerline miles and the road hierarchy** | Principal arterial, minor arterial, collector, local. Commercial viability tracks the hierarchy almost exactly. Know what class your frontage is. | Transport |
| 14 | p21 | **Water, sewer and STEP: the real buildability line** | Areas served by water, sewer, or STEP systems. Sewer availability is the binding constraint on development intensity, and it is invisible from the listing. | Water |
| 15 | p22 | **GNRC's forecast and what it means for holding periods** | Regional forecasts tie Rutherford's future to metro Nashville. Long-hold assumptions should be tested against this, not against the last three years. | — |
| 16 | p23 | **Scenario planning: the county modeled its own futures** | Stakeholders evaluated growth scenarios before committing. Reading which scenario won tells you which direction policy will lean. | — |
| 17 | p25 | **Three community priorities, in the county's own words** | Proactive investments, tackling challenges, aligning growth with infrastructure capacity. Policy follows stated priorities more reliably than people expect. | — |
| 18 | p26 | **How the plan was built, and who shaped it** | The outreach process determines whose interests the plan protects. Worth knowing before you argue a rezoning in front of the commission. | — |
| 19 | p27 | **Where participation came from** | 28 stakeholder meetings, 375+ workshop participants, 960+ survey responses, mapped by home and work location. Participation density predicts opposition density. | — |
| 20 | p28 | **The four goals, stated plainly** | Preserve Character. Manage Growth. Enable Prosperity. Align Infrastructure. Every recommendation in the plan maps to one of these four. | — |
| 21 | p29 | **Character areas replaced land use — the biggest shift in the plan** | The county moved from separating uses to governing form and character. That is a fundamentally different negotiation, and it favors applicants who present well-designed plans. | — |
| 22 | p30 | **The character area designations, one by one** | Rural Preserve, Rural Living, County Suburban, Crossroads, Municipalities. Each carries different density expectations. Match your pro forma to the designation. | — |
| 23 | p31 | **Rural Preserve: under 1 unit per 5 to 15 acres** | State law permits 5-acre splits by right with no new roads or utilities. The plan recommends a voluntary 15-acre district. The gap between those two numbers is the whole game. | — |
| 24 | p32 | **Rural Living: what the county will actually approve** | Two stories maximum, large setbacks, minimal driveways. Design to this and approval gets easier. Fight it and you spend a year. | — |
| 25 | p33 | **County Suburban: 3 to 5 units per acre** | This is the density band most subdivisions sit in. Anything above it needs a planned district and a persuasive case. | — |
| 26 | p34 | **The Marketability and Developability map — the county's own deal screen** | Marketable means larger lots, cleared land, lower land values, close to roads, interchanges and schools. Developable means water, sewer, transport capacity, flat land, soils that perc, fewer sinkholes. The county published its own buy-box. | Suitability |
| 27 | p35 | **Transportation priorities and the 2045 forecast** | Traffic up 26% by 2045, average speeds down 14%, congested travel doubling. Capacity projects are where that pressure gets relieved — and where value concentrates. | MTP |
| 28 | p36 | **Fix-it-First: why maintenance beats expansion** | The county is prioritizing maintaining existing assets over building new. That shifts where growth is viable and makes existing-corridor infill more attractive than greenfield. | — |
| 29 | p38 | **Goal 1 — Managing Growth: compatible development near existing centers** | Growth is directed toward cities, towns and crossroads. Parcels adjacent to existing development have a materially easier path than isolated ones. | — |
| 30 | p39 | **Goal 2 — Preserving Character: conservation and the rural countryside** | Historic, cultural and agricultural assets get protection. If your thesis requires converting protected rural land, the plan is against you. | — |
| 31 | p40 | **Goal 2 continued — the action table and its horizons** | Proposed actions with Short, Mid and Long-Term horizons and a lead entity for each. The horizon column is a timeline you can underwrite against. | — |
| 32 | p41 | **Goal 3 — Enabling Prosperity: housing mix and affordability** | A mix of housing options to support an affordable quality of life. This is the policy opening for missing-middle and small multifamily. | — |
| 33 | p42 | **Goal 3 continued — the prosperity actions** | Specific proposed actions with horizons. Read these as the county telling you which applications it wants to approve. | — |
| 34 | p43 | **Goal 4 — Aligning Infrastructure with development** | Coordinate land use and infrastructure so capacity actually serves development. This is the goal that decides whether your parcel gets sewer. | — |
| 35 | p44 | **Goal 4 continued — utility expansion actions** | Coordinate utility infrastructure expansion. Each action has a horizon and a lead entity. Track these and you know where capacity arrives next. | — |
| 36 | p46 | **The functional plans coming next** | Open space, transportation, utilities and more. Each functional plan is another document with another set of commitments to read ahead of the market. | — |
| 37 | p47 | **Capital Improvement Budgets — the most honest document the county produces** | The plan says it directly: there is no more significant policy than the budget. Budgets are where stated priorities become funded commitments. This is the single highest-value page for an investor. | — |
| 38 | p48 | **Intergovernmental coordination and why deals stall** | Implementation depends on county, regional, state and federal partners. Multi-agency projects slip. Price the slip. | — |
| 39 | p49 | **How the plan gets amended — and how you participate** | Minor amendments, progress reports, significant updates. There is a formal process for changing the plan. Most property owners never learn it exists. | — |
| 40 | p3 | **Who sits on the Planning Commission** | Thirteen named commissioners and the county planning staff. These are the people who vote on rezonings. Knowing the body is basic diligence. | — |
| 41 | p4 | **The statutory basis: TCA Title 13 Chapter 4** | The plan exists under Tennessee Code Annotated Title 13, Chapter 4. Understanding the statute tells you what the commission can and cannot legally do. | — |

---

## Post structure

Roughly 700–1,100 words. Five beats:

1. **What the page says** — a short quote or close paraphrase, cited by page
   number. The reader should be able to open the PDF and find it.
2. **What it means in plain terms** — strip the planning vocabulary.
3. **The map, rebuilt** — where there is one. Same filters, current data, and a
   note on what has changed since the plan was drawn.
4. **What it means for an investor or a first-time buyer** — the part nobody
   else writes. Both audiences, because the same policy reads differently to
   each.
5. **What to verify** — the call to make, the department, the number.

## Rules

- Cite the page number every time. The authority comes from the reader being
  able to check you.
- Never present the plan as binding. It is advisory and it says so on page 7.
  An investor who confuses the two will misprice entitlement risk.
- Where your read differs from the plan's intent, say so and say why.
- No prediction of commission votes.
- Standard compliance block on every post.
