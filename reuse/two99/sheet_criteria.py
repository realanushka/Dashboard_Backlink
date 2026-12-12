# dashboard reuse copy — Copied from Two99/work/sheet_criteria.py manual criteria. Original unchanged.
# Criteria from the manual review sheet "Listing - Sheet1.pdf" (spelling normalised).
# Key = site key used in the tracker (host without www + path).
DIR = "Directory / Listing"
BIZ = "Directory / Listing (business listing)"
BLOG = "Blog Posting"
NOACC = "Not accessible (manually checked)"
SVC = "Service-based site"
MAP = "Map-like website"
PNF = "Page not found"

SHEET = {
    # Business and local directories
    "foursquare.com": "Product-based website (no use)",
    "yellowpages.com": NOACC, "superpages.com": NOACC, "manta.com": NOACC, "angi.com": NOACC,
    "mapquest.com": MAP, "citysearch.com": MAP,
    "hotfrog.com": BIZ, "chamberofcommerce.com": BIZ, "showmelocal.com": BIZ, "ezlocal.com": BIZ,
    "uscity.net": BIZ, "brownbook.net": BIZ, "ibegin.com": BIZ,
    "tupalo.com": "Forbidden (403)",
    "dataaxle.com": "Search site",
    "cylex.com": "Domain for sale (redirects to domains.atom.com)",
    "local.com": "Site not functioning well",
    # Startup, SaaS
    "crunchbase.com": "Sales website",
    "wellfound.com": BLOG, "capterra.com": BLOG, "getapp.com": BLOG,
    "softwareadvice.com": "Software site",
    "g2.com": DIR, "alternativeto.net": BLOG, "stackshare.io": BLOG,
    # Social / bookmarking
    "diigo.com": BLOG, "mix.com": BLOG, "instapaper.com": "Document uploading",
    "bizsugar.com": BLOG, "folkd.com": "Forbidden (403)", "raindrop.io": BLOG,
    # Q&A
    "stackexchange.com": BLOG, "moz.com/community": BLOG,
    # Niche forums
    "warriorforum.com": DIR, "digitalpoint.com": "Service-based company", "trafficplanet.com": "Not found",
    # Guest posts
    "searchenginejournal.com": DIR, "searchenginewatch.com": DIR, "cloudways.com/blog": DIR,
    "wpexplorer.com": "Service-based company", "martechseries.com": DIR,
    # Journalist
    "featured.com": DIR, "qwoted.com": BLOG, "sourceofsources.com": PNF,
    # Industry-specific (Avvo left blank in the sheet)
    "findlaw.com": BLOG + ", " + DIR,
    "ratemds.com": PNF, "homeadvisor.com": PNF, "buildzoom.com": PNF,
    "opentable.com": DIR, "zillow.com": DIR, "redfin.com": DIR,
    "trulia.com": SVC, "cars.com": SVC, "autotrader.com": SVC,
    "dealerrater.com": "403 error", "cargurus.com": "Unavailable in India",
    "hotels.com": SVC, "expedia.com": SVC, "booking.com": SVC,
    "nerdwallet.com": DIR, "bankrate.com": DIR, "wallethub.com": DIR, "smartasset.com": SVC,
    # Press release
    "openpr.com": DIR,
    # Shared source list
    "us.enrollbusiness.com": "Search platform", "callupcontact.com": PNF,
    "zipleaf.us": DIR, "find-us-here.com": DIR, "askmap.net": "Search platform",
    "a-zbusinessfinder.com": DIR, "iformative.com": DIR, "place123.net": DIR, "freelistingusa.com": DIR,
    "bizidex.com": MAP, "provenexpert.com": DIR, "trueen.com": DIR, "gravitysplash.com": BLOG,
    "locable.com": DIR, "ikeanded.com": DIR, "zeemaps.com": MAP, "zumvu.com": DIR,
    "letterboxd.com": DIR, "viki.com": "Streaming platform",
}

# Sheet values that mean the site could not be used/opened during the manual check
PROBLEM = ("Not accessible", "Forbidden", "Page not found", "Not found", "403 error",
           "Unavailable in India", "not functioning", "Domain for sale")
