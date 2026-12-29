{
  const $ = id => document.getElementById(id);
  const EMAIL = 'kashyap.katyayani@gmail.com';

  // Mobile menu
  const menu = $('menu'), nav = $('nav');
  const setMenu = open => { nav.classList.toggle('open', open); menu.setAttribute('aria-expanded', open); };
  menu.addEventListener('click', () => setMenu(!nav.classList.contains('open')));
  nav.addEventListener('click', e => { if (e.target.closest('a')) setMenu(false); });
  addEventListener('keydown', e => {
    if (e.key === 'Escape' && nav.classList.contains('open')) { setMenu(false); menu.focus(); }
  });

  // "Ask about this" links choose the matching service in the form
  document.querySelectorAll('[data-service]').forEach(a =>
    a.addEventListener('click', () => { showForm(); $('service').value = a.dataset.service; }));

  // Enquiry: Netlify Forms stores it. The page says "sent" only when Netlify
  // accepts it; otherwise the visitor gets a ready-made email to send.
  // Other hosts cannot store it, so add any custom domain of the Netlify site here.
  const FORM_HOSTS = ['researchnest-guidance.netlify.app'];
  const form = $('inquiryForm'), ready = $('ready'), sent = $('sent'), send = $('send');
  const showForm = () => { ready.hidden = sent.hidden = true; form.hidden = false; };
  const deliver = async () => {
    if (!FORM_HOSTS.includes(location.hostname)) return false;
    const stop = new AbortController(), timer = setTimeout(() => stop.abort(), 15000);
    try {
      const res = await fetch('/', {
        method: 'POST', signal: stop.signal,
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: new URLSearchParams(new FormData(form)).toString()
      });
      return res.ok;
    } catch { return false; } finally { clearTimeout(timer); }
  };

  form.addEventListener('submit', async e => {
    e.preventDefault();
    if (send.disabled) return;
    const v = id => $(id).value.trim();
    for (const id of ['name', 'message']) {
      $(id).setCustomValidity(v(id) ? '' : 'Please fill in this field.');
      if (!v(id)) { $(id).reportValidity(); return; }
    }
    const subject = `Research enquiry: ${v('service')} (${v('name')})`;
    const details = [['Name', v('name')], ['Email', v('email')], ['Phone', v('phone')], ['Service', v('service')]];
    const text = details.filter(d => d[1]).map(d => d.join(': ')).join('\n') + '\n\n' + v('message');
    $('mailLink').href = `mailto:${EMAIL}?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(text.replace(/\n/g, '\r\n'))}`;
    $('mailText').value = `To: ${EMAIL}\nSubject: ${subject}\n\n${text}`;
    $('copy').textContent = 'Copy message';
    send.disabled = true; send.textContent = 'Sending…';
    $('subject').value = subject;
    const ok = await deliver();
    send.disabled = false; send.textContent = 'Send research enquiry';
    form.hidden = true;
    if (ok) { form.reset(); sent.hidden = false; $('sentTitle').focus(); }
    else { ready.hidden = false; $('readyTitle').focus(); }
  });
  for (const id of ['name', 'message']) $(id).addEventListener('input', () => $(id).setCustomValidity(''));

  $('again').addEventListener('click', () => { showForm(); $('name').focus(); });
  $('edit').addEventListener('click', () => { showForm(); $('name').focus(); });
  $('copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('mailText').value); $('copy').textContent = 'Copied'; }
    catch { $('mailText').select(); $('copy').textContent = 'Selected, now press copy'; }
  });
}
