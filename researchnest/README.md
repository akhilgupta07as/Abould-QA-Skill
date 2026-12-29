# ResearchNest website

Plain HTML, CSS and JavaScript. There is no build step: upload the files in this folder to any static host.

- Preview locally: `python3 -m http.server` in this folder, then open http://localhost:8000
- The enquiry form sends through FormSubmit (formsubmit.co) to the address in `script.js`. The first enquiry from the live site should trigger an activation email to that address: open it and confirm, then send a second test.
- If FormSubmit does not confirm delivery, the visitor gets a ready-made email to send instead.
- If the site moves to a new address, replace the old one in `index.html`, `robots.txt` and `sitemap.xml`.
