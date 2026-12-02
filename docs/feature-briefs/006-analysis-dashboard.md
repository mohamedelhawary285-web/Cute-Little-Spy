# 006 — Analysis Dashboard

## Specify input

Build the analysis dashboard that compares our company with selected competitors to define our
market position. Users choose which competitors, which period, region and product category to
compare; filters apply to all views. Only approved data is used. Each view explains which data it
uses and links to the underlying records.

Views:
1. **Feature comparison matrix**: products/features as rows, companies as columns; highlights
   where we lead or lag.
2. **Price positioning**: our prices vs competitors per product or category (min/avg/max, index
   vs market average), in base currency.
3. **SWOT**: strengths, weaknesses, opportunities, threats for our company, drafted by AI from the
   data with links to evidence; users can edit and save it.
4. **2-axis positioning map**: companies plotted on two user-chosen axes (e.g. price index vs
   feature coverage, rating vs branch count).
5. **Market share and trends**: share by segment and period; revenue, headcount, rating and price
   trends over time.
6. **Branch location map**: our and competitors' branches on a map with filters, density and
   "nearest competitor" distance per branch.
7. **Gap and opportunity list**: features, segments, price bands or areas where competitors are
   weak or absent, ranked.
8. **AI positioning recommendations**: a written summary of our market position and 3–5
   recommended moves, each citing the data behind it; labelled AI-generated.

Empty states explain what data is needed for each view. All views work in English and Arabic.

User stories:
- P1: As an Analyst, I compare our features and prices with 3 chosen competitors.
- P1: As an Analyst, I see our branches vs competitor branches on a map.
- P2: As an Analyst, I view a positioning map with axes I choose.
- P2: As an Analyst, I generate, edit and save a SWOT and AI recommendations.
- P2: As a Viewer, I see market share and trend charts.
- P3: As an Analyst, I see a ranked gap and opportunity list.

Success criteria: dashboard loads in under 2 seconds for a tenant with 20 competitors and 50,000
records.

## Plan notes

- Aggregations as SQL views/functions (RLS-safe, `security invoker`); heavy ones precomputed by
  the worker into `analysis_snapshots`.
- AI SWOT/recommendations generated from aggregated facts (not raw rows) with citations to record
  ids; stored in `analysis_insights` with prompt version.
- Chart library chosen in plan; must support RTL axes and Arabic labels.
