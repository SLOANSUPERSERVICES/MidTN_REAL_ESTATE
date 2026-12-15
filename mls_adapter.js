/* MLS Grid adapter — dark until a licence exists.
 *
 * Realtracs serves IDX through a RESO-certified MLS Grid Web API. This file
 * defines the shape the site expects so that turning listings on is a config
 * change rather than a rebuild. It deliberately does nothing until
 * MLS.enabled is true and a token is present.
 *
 * Why it is not wired to a portal instead
 * ---------------------------------------
 * Redfin, Zillow and Realtor.com display licensed data under contract. Taking
 * listing content from them would put it on a licensed agent's site without
 * display rights. The recorded-sale analysis the site already runs needs no
 * licence because deeds and assessments are public record. Listings are not.
 *
 * The token never belongs in this file
 * ------------------------------------
 * This repository is public. MLS Grid tokens are bearer tokens — anyone with
 * one can pull the whole feed under Cam's licence. The browser must never see
 * it. The only correct wiring is a server-side proxy (Netlify/Cloudflare
 * function) holding MLSGRID_TOKEN as an environment secret, with
 * ALLOWED_ORIGIN pinned to the exact domain, and this file pointed at that
 * proxy. If you find yourself pasting a token below, stop.
 *
 * Usage limits worth knowing before building against it
 * -----------------------------------------------------
 * MLS Grid rate-limits and requires replication rather than live querying:
 * pull changes on a schedule using ModificationTimestamp, cache locally, and
 * serve from the cache. A page that queries the API per visitor will get the
 * licence suspended. The daily GitHub Action is the right place for the pull.
 */

var MLS = {
  enabled: false,

  /* Point this at the proxy, never at MLS Grid directly. */
  proxy: '',                       // e.g. '/.netlify/functions/mls'
  originatingSystem: 'realtracs',

  /* RESO Data Dictionary field names. These are what the soft-market table
     and the deal scanner expect; the proxy should pass them through
     unrenamed so nothing here has to translate. */
  fields: [
    'ListingKey', 'ListingId', 'StandardStatus',
    'UnparsedAddress', 'City', 'PostalCode', 'CountyOrParish',
    'ListPrice', 'OriginalListPrice', 'ClosePrice',
    'DaysOnMarket', 'CumulativeDaysOnMarket',
    'OnMarketDate', 'ListingContractDate', 'ModificationTimestamp',
    'LivingArea', 'LotSizeAcres', 'YearBuilt',
    'BedroomsTotal', 'BathroomsTotalInteger',
    'PropertyType', 'PropertySubType',
    'PublicRemarks', 'ParcelNumber'
  ],

  /* The query the Soft market tab wants: stale inventory, still available. */
  staleQuery: function(days, counties){
    days = days || 120;
    var cutoff = new Date(Date.now() - days * 86400000).toISOString();
    var where = [
      "StandardStatus eq 'Active'",
      'OnMarketDate le ' + cutoff,
      '(' + (counties || ['Rutherford', 'Bedford'])
        .map(function(c){ return "CountyOrParish eq '" + c + "'"; })
        .join(' or ') + ')'
    ].join(' and ');
    return '$filter=' + encodeURIComponent(where)
         + '&$select=' + this.fields.join(',')
         + '&$orderby=OnMarketDate asc&$top=200';
  },

  /* Returns [] while dark, so every caller can treat it as "no listings yet"
     rather than branching on whether the feed exists. */
  stale: function(days, counties){
    if(!this.enabled || !this.proxy) return Promise.resolve([]);
    return fetch(this.proxy + '?' + this.staleQuery(days, counties))
      .then(function(r){
        if(!r.ok) throw new Error('MLS proxy ' + r.status);
        return r.json();
      })
      .then(function(j){ return j.value || []; })
      .catch(function(e){
        console.warn('[mls] feed unavailable:', e.message);
        return [];
      });
  },

  /* The join that makes this worth doing. A listing alone says what someone
     is asking. Crossed against the assessor it says whether the ask is
     defensible, and against the deed it says whether the seller can afford to
     move. Neither portal shows that, because neither has the deed. */
  enrich: function(listing, parcel){
    if(!parcel) return listing;
    listing.__assessed = parcel.TotalValue || null;
    listing.__askToAssessed = (listing.ListPrice && parcel.TotalValue)
      ? listing.ListPrice / parcel.TotalValue : null;
    listing.__sellerPaid = parcel.SalePrice || null;
    listing.__basisMultiple = (listing.ListPrice && parcel.SalePrice > 1000)
      ? listing.ListPrice / parcel.SalePrice : null;
    listing.__cut = (listing.OriginalListPrice && listing.ListPrice)
      ? listing.OriginalListPrice - listing.ListPrice : 0;
    return listing;
  }
};

if(typeof module !== 'undefined') module.exports = MLS;
