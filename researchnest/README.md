# ResearchNest website

Plain HTML, CSS and JavaScript. There is no build step: upload the files in this folder to any static host.

- Preview locally: `python3 -m http.server` in this folder, then open http://localhost:8000
- The enquiry form uses Netlify Forms. Submissions appear under Forms in the Netlify project; email notifications are set there.
- It sends only on the hosts listed in `FORM_HOSTS` in `script.js`. If Netlify does not accept it, the visitor gets a ready-made email to send instead.
- If the site moves to a new address, replace the old one in `index.html`, `robots.txt` and `sitemap.xml`.
- Keep `google6422f87b91ec894f.html`: Google Search Console needs it to keep the site verified.
