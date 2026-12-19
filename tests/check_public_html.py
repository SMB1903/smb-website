#!/usr/bin/env python3
"""Standing gate: the public HTML must not carry members-only destinations or loose third-party code.

Run: python3 tests/check_public_html.py   (exit 1 on any failure)
Parses the HTML (not grep) so comments and prose cannot mask or fake a hit.
"""
import os, re, sys
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["index.html", "second-chance/index.html", "back-in-time/index.html", "404.html"]
PRIVATE_HOSTS = ("drive.google.com", "teamup.com")
LOOSE_SCRIPT = ("identity.netlify.com", "/cdn-cgi/", "unpkg.com")

class Sweep(HTMLParser):
    def __init__(self):
        super().__init__(); self.hrefs = []; self.scripts = []; self.link_keys = set(); self.in_script = False; self.js = ""; self.imgs = []
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a" and a.get("href"): self.hrefs.append(a["href"])
        if tag == "script":
            self.in_script = True
            if a.get("src"): self.scripts.append(a["src"])
        if a.get("data-member-link"): self.link_keys.add(a["data-member-link"])
        if tag == "img" and a.get("src"): self.imgs.append(a["src"])
    def handle_endtag(self, tag):
        if tag == "script": self.in_script = False
    def handle_data(self, d):
        if self.in_script: self.js += d

fails = []
for page in PAGES:
    p = Sweep(); p.feed(open(os.path.join(ROOT, page), encoding="utf-8").read())
    for h in p.hrefs:
        if any(host in h for host in PRIVATE_HOSTS) or h.startswith("mailto:"):
            fails.append(f"{page}: members-only destination in public HTML: {h}")
    for s in p.scripts:
        if any(x in s for x in LOOSE_SCRIPT):
            fails.append(f"{page}: loose/unused third-party script: {s}")
    # every local <img src> must resolve to a real file (a typo'd path is a broken picture on the live page)
    for src in p.imgs:
        if src.startswith(("http:", "https:", "data:", "//")) or not src: continue
        f = os.path.normpath(os.path.join(ROOT, os.path.dirname(page), src.split("?")[0]))
        if not os.path.isfile(f): fails.append(f"{page}: <img> points at a missing file: {src}")
    if page == "back-in-time/index.html" and "../images/gallery/bit-christmas-concert.jpg" not in p.imgs:
        fails.append(f"{page}: gallery is missing the Christmas concert photo")
    # parity: every data-member-link key in the HTML must be consumed by a loadLinks() in that page's JS,
    # and a page with keys must define loadLinks at all.
    if p.link_keys:
        if "function loadLinks" not in p.js:
            fails.append(f"{page}: data-member-link keys present but no loadLinks() consumer")
        if "data-member-link" not in p.js:
            fails.append(f"{page}: JS never queries [data-member-link]")
for page in ["index.html", "second-chance/index.html", "back-in-time/index.html"]:
    if 'name="referrer"' not in open(os.path.join(ROOT, page), encoding="utf-8").read():
        fails.append(f"{page}: no <meta name=referrer> (invite tokens travel in the URL)")
CANON = {"index.html": "https://saintmarysband.ca/", "second-chance/index.html": "https://saintmarysband.ca/second-chance/", "back-in-time/index.html": "https://saintmarysband.ca/back-in-time/"}
sitemap = open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8").read()
for page, url in CANON.items():
    src = open(os.path.join(ROOT, page), encoding="utf-8").read()
    if ('<link rel="canonical" href="%s">' % url) not in src and ('<link rel="canonical" href="%s">' % url.rstrip("/")) not in src:
        fails.append(f"{page}: missing self-canonical {url}")
    if ("<loc>%s</loc>" % url) not in sitemap: fails.append(f"sitemap.xml: missing {url}")
for page in ["index.html", "second-chance/index.html", "back-in-time/index.html"]:
    if "BandHall_CleaningSchedule.pdf" in open(os.path.join(ROOT, page), encoding="utf-8").read():
        fails.append(f"{page}: still references the removed BandHall_CleaningSchedule.pdf")
for gone in ["admin", ".github/workflows/compress-images.yml", "CMS_SETUP.md", "documents/BandHall_CleaningSchedule.pdf"]:
    if os.path.exists(os.path.join(ROOT, gone)):
        fails.append(f"retired path still present: {gone}")

# Newsletter: sign-ups go straight to EmailOctopus (one embed, exactly once — EmailOctopus says a
# duplicated embed breaks the form), inside the #newsletter box; the old Formspree checkbox is gone.
EO_FORM = "44091ea8-fbe3-11f1-9bcc-4dd05d4f9e50"
class Newsletter(HTMLParser):
    def __init__(self):
        super().__init__(); self.box_depth = 0; self.embeds = []; self.form_inputs = []; self.in_form = False
        self.layout_depth = 0; self.layout_seen = False; self.box_in_layout = None; self.box_after_form = None
        self.form_closed = False; self.form_layout_depth = None; self.box_layout_depth = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div" and (self.layout_depth or "contact-layout" in (a.get("class") or "")):
            self.layout_depth += 1; self.layout_seen = True
        if tag == "div" and a.get("id") == "newsletter":
            self.box_style = (a.get("style") or "").replace(" ", "").lower()
            self.box_in_layout = self.layout_depth > 0; self.box_after_form = self.form_closed
            self.box_layout_depth = self.layout_depth
        if tag == "div" and (self.box_depth or a.get("id") == "newsletter"): self.box_depth += 1
        if tag == "script" and "eomail" in (a.get("src") or ""):
            self.embeds.append((a.get("src"), a.get("data-form"), self.box_depth > 0))
        if tag == "form" and "contact-form" in (a.get("class") or ""):
            self.in_form = True; self.form_layout_depth = self.layout_depth
        if tag == "input" and self.in_form: self.form_inputs.append(a.get("name"))
    def handle_endtag(self, tag):
        if tag == "form" and self.in_form: self.in_form = False; self.form_closed = True
        if tag == "div" and self.box_depth: self.box_depth -= 1
        if tag == "div" and self.layout_depth: self.layout_depth -= 1
index_src = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
nl = Newsletter(); nl.feed(index_src)
# David 2026-12-19 (supersedes "centred on the page" + "#8B0000 button" from earlier the same day):
# box sits in the RIGHT column directly under the Send Message button (same column as the contact
# form), and matches the contact form's look: tan #E8D5A8 boxes, small uppercase spaced heading,
# Subscribe button styled like Send Message.
# (the box is itself a <div>, so its counted depth already includes itself: +1 vs the form)
if not (nl.box_in_layout and nl.box_after_form and nl.form_layout_depth is not None
        and nl.box_layout_depth == nl.form_layout_depth + 1):
    fails.append("index.html: #newsletter box must sit in the contact form's column, right after the form")
def css_rule(selector_re, prop_re):
    return re.search(selector_re + r"[^{]*\{[^}]*" + prop_re, index_src, re.I)
# David 2026-12-19: contact + newsletter boxes "slightly brighter so people can read it better, same feel".
# One shared --field-bg, lighter than the old tan #E8D5A8 but still warm (not white), used by both;
# placeholder hint text darker than the old 40% ink.
def lum(hexs):
    r, g, b = (int(hexs[i:i+2], 16) / 255 for i in (0, 2, 4))
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
fb = re.search(r"--field-bg:\s*#([0-9A-Fa-f]{6})", index_src)
if not fb:
    fails.append("index.html: no --field-bg colour defined")
else:
    v = fb.group(1)
    if not (lum(v) > lum("E8D5A8") and int(v[4:6], 16) < int(v[0:2], 16) - 0x10):
        fails.append(f"index.html: --field-bg #{v} must be brighter than #E8D5A8 yet still warm (blue well below red)")
for sel in (r"#newsletter(?=\s*\{)", r"#newsletter\s+input\.form-control(?=\s*\{)", r"\.form-group\s+textarea(?=\s*\{)"):
    if not css_rule(sel, r"background:\s*var\(--field-bg\)"):
        fails.append(f"index.html: {sel} must use background: var(--field-bg)")
if re.search(r"#E8D5A8", index_src[:index_src.find("</style>")]) and re.search(r"(\.form-group|#newsletter)[^{]*\{[^}]*#E8D5A8", index_src):
    fails.append("index.html: contact/newsletter CSS still uses the old tan #E8D5A8")
for m in re.finditer(r"placeholder[^{]*\{[^}]*rgba\(61,\s*0,\s*0,\s*([0-9.]+)\)", index_src):
    if float(m.group(1)) < 0.55:
        fails.append(f"index.html: placeholder text too faint (alpha {m.group(1)}; need >= 0.55)")
# David 2026-12-19: Directors boxes "slightly lighter" too — same shared --field-bg as the contact boxes.
directors = re.search(r'<section id="directors">(.*?)</section>', index_src, re.S)
if not directors:
    fails.append("index.html: no #directors section")
else:
    dbg = re.findall(r"background:\s*([^;\"]+)", directors.group(1))
    if len(dbg) < 2 or any(v.strip() != "var(--field-bg)" for v in dbg):
        fails.append(f"index.html: Directors boxes must use background: var(--field-bg), found {dbg}")
if "#E8D5A8" in index_src.replace("(was #E8D5A8", ""):
    fails.append("index.html: the old darker tan #E8D5A8 is still used somewhere")
# David 2026-12-19: the gold "Past Concerts" bar "a little lighter, closer to the original (#C9A84C)
# than to the new contact boxes (--field-bg #F3E7C8)". Asked for all 3 band pages, then David chose to
# leave Second Chance and Back in Time as they were — so only the SMB page is held to it. Resting
# colour and the mouse-out restore must agree, or the bar snaps back to the old gold after a hover.
for page in ["index.html"]:
    src = open(os.path.join(ROOT, page), encoding="utf-8").read()
    m = re.search(r'<button id="past-concerts-toggle"[^>]*>', src, re.S)
    if not m:
        fails.append(f"{page}: no past-concerts toggle"); continue
    tag = m.group(0)
    rest = re.search(r"background:\s*#([0-9A-Fa-f]{6})", tag)
    out = re.search(r"onmouseout=\"this\.style\.background='#([0-9A-Fa-f]{6})'", tag)
    if not rest or not out or rest.group(1).upper() != out.group(1).upper():
        fails.append(f"{page}: past-concerts bar resting colour and mouse-out colour must match"); continue
    v = rest.group(1)
    lo, hi = lum("C9A84C"), lum("F3E7C8")
    if not (lo < lum(v) < (lo + hi) / 2):
        fails.append(f"{page}: past-concerts bar #{v} must be lighter than #C9A84C but closer to it than to #F3E7C8")
# David 2026-12-19: the "Thank you! You're on our list!" message must match the box's description text
# (Cormorant Garamond, same size and colour) instead of EmailOctopus's default Helvetica 16px.
if not (css_rule(r"#newsletter\s+\.emailoctopus-success-message", r"font-family:\s*'Cormorant Garamond'")
        and css_rule(r"#newsletter\s+\.emailoctopus-success-message", r"color:\s*var\(--cream-dim\)")):
    fails.append("index.html: newsletter success message must use Cormorant Garamond in var(--cream-dim) like the description")
if not css_rule(r"#newsletter\s+h1", r"text-transform:\s*uppercase"):
    fails.append("index.html: newsletter heading must be uppercase like the contact labels")
if not css_rule(r"#newsletter\s+[^{]*\[type=.?submit.?\]", r"background:\s*linear-gradient\(135deg,\s*var\(--gold\)"):
    fails.append("index.html: Subscribe button must use the Send Message (btn-primary) gradient")
if len(nl.embeds) != 1:
    fails.append(f"index.html: expected exactly 1 EmailOctopus embed, found {len(nl.embeds)}")
for src, form_id, boxed in nl.embeds:
    if not (src or "").startswith(f"https://eomail5.com/form/{EO_FORM}.js") or form_id != EO_FORM:
        fails.append(f"index.html: EmailOctopus embed points at the wrong form: {src} / {form_id}")
    # EmailOctopus lets browsers cache the form script for 4h (max-age=14400), so a visitor kept seeing
    # the OLD "check your inbox" text after double opt-in was turned off (reproduced 2026-12-19). A ?v=
    # tag on our embed forces a fresh copy; bump it whenever the form is changed in EmailOctopus.
    if not re.search(r"\.js\?v=[\w.-]+$", src or ""):
        fails.append(f"index.html: EmailOctopus embed needs a ?v= version tag to beat the 4h cache: {src}")
    if not boxed: fails.append("index.html: EmailOctopus embed is not inside the #newsletter box")
# EmailOctopus draws its description and thank-you text in dark ink, and this site's --cream is
# dark maroon (#3D0000) — so the box must never fall back to var(--cream) or the text vanishes.
if "var(--cream)" in getattr(nl, "box_style", "") or re.search(r"#newsletter\s*\{[^}]*background:\s*var\(--cream\)", index_src):
    fails.append("index.html: #newsletter box must not use var(--cream) (dark maroon); EmailOctopus text is dark")
# reCAPTCHA is on (David 2026-12-19) and EmailOctopus hides Google's badge, so Google's terms require
# the standard notice with links to Google's Privacy Policy and Terms, directly after the box.
notice = re.search(r'<div id="newsletter">.*?</div>\s*(?:<!--.*?-->\s*)?<p[^>]*id="recaptcha-notice"[^>]*>(.*?)</p>', index_src, re.S)
if not notice:
    fails.append("index.html: no #recaptcha-notice paragraph directly under the #newsletter box")
else:
    t = notice.group(1)
    if "protected by reCAPTCHA" not in t or "https://policies.google.com/privacy" not in t or "https://policies.google.com/terms" not in t:
        fails.append("index.html: #recaptcha-notice must say 'protected by reCAPTCHA' and link Google's privacy + terms pages")
if "newsletter" in nl.form_inputs:
    fails.append("index.html: contact form still has the old Formspree newsletter checkbox")
if not nl.form_inputs or "email" not in nl.form_inputs:
    fails.append("index.html: contact form (Formspree) lost its email field")

checked = f"checked {len(PAGES)} pages"
if fails:
    print("\n".join(fails)); print(f"FAIL ({len(fails)}) — {checked}"); sys.exit(1)
print(f"OK — {checked}, no members-only destinations, no loose scripts, retired paths absent")
