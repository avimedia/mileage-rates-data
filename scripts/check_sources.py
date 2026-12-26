"""Prints a line per official source that shows a rate the feed doesn't have. No output: nothing to do."""
import datetime, html, json, re, sys, urllib.request

FEED = sys.argv[1] if len(sys.argv) > 1 else "docs/MileageRates.json"
today = datetime.date.today()
# In January and February this year's rates may still be missing; from March look for next year's.
target = today.year if today.month <= 2 else today.year + 1

GOV = "https://www.regjeringen.no"
# Personalmeldinger: where the state's rate is announced, also in the middle of an agreement period.
SPH = GOV + "/no/tema/arbeidsliv/Statlig-arbeidsgiverpolitikk/statens-personalhandbok/sph-meldinger/id3074219/"
YEAR_PAGES = {
    "NO": "https://www.skatteetaten.no/satser/bilgodtgjorelse-kilometergodtgjorelse/",
    # Skatteverket publishes one page per year; it existing at all is the signal.
    "SE": f"https://www.skatteverket.se/privat/skatter/beloppochprocent/{target}",
    "DK": "https://skat.dk/en-us/businesses/employees-and-pay/transport-allowance/taxable-and-tax-free-transport-allowance",
}


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "mileage-rates-data checker"})
    return urllib.request.urlopen(request, timeout=30).read().decode("utf-8", "ignore")


def text_of(page):
    page = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", page)))


def check_state_rate(rates):
    """Norway's state rate (allowancePerKm): every recent message that sets a km rate must match the feed."""
    known = {round(r["allowancePerKm"], 2) for r in rates if r["region"] == "NO"}
    index = fetch(SPH)
    links = {link for year in (target - 1, target)
             for link in re.findall(rf'href="(/[^"?]*/sph-meldinger/{year}/[^"?]+)"', index, re.I)}
    if not links:
        yield f"NO: found no personalmeldinger on {SPH}; the page may have changed"
    for link in sorted(links):
        for rate in re.findall(r"kilometergodtgjørelse er:? kr\.? ?(\d+,\d+) pr\.? ?km", text_of(fetch(GOV + link)), re.I):
            if float(rate.replace(",", ".")) not in known:
                yield f"NO: {GOV + link} sets the state rate to {rate} kr/km, which the feed doesn't have"


def check_state_rate_at_skatteetaten(rates):
    """Skatteetaten repeats the state rate in a note. It comes later than the message, but regjeringen.no
    answers 403 to GitHub's servers, so this is what works from the scheduled run."""
    known = {round(r["allowancePerKm"], 2) for r in rates if r["region"] == "NO"}
    url = YEAR_PAGES["NO"]
    found = re.findall(r"Statens sats for kjøregodtgjørelse.{0,120}?(\d+,\d+) kroner per kilometer", text_of(fetch(url)))
    if not found:
        yield f"NO: found no state rate on {url}; the page may have changed"
    for rate in found:
        if float(rate.replace(",", ".")) not in known:
            yield f"NO: {url} gives the state rate as {rate} kr/km, which the feed doesn't have"


def check_year_pages(rates):
    for region, url in YEAR_PAGES.items():
        if any(r["region"] == region and r["validFrom"] >= f"{target}-01-01" for r in rates):
            continue
        try:
            text = text_of(fetch(url))
        except Exception as error:
            if region != "SE":  # For Sweden a missing page just means the year isn't out yet.
                yield f"{region}: could not fetch {url} ({error}); the page may have moved"
            continue
        if re.search(rf"\b{target}\b", text):
            yield f"{region}: {url} mentions {target}, but the feed has no {target} entry"


rates = json.load(open(FEED))["rates"]
for name, check in (("the personalmeldinger", check_state_rate), ("Skatteetaten's state rate", check_state_rate_at_skatteetaten)):
    try:
        for finding in check(rates):
            print(finding)
    except Exception as error:
        print(f"NO: could not check {name} ({error})")
for finding in check_year_pages(rates):
    print(finding)
