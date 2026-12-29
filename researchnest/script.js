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

  // Enquiry: the page writes the email, the visitor sends it.
  // Nothing is sent from here, so the page never claims that it was.
  const form = $('inquiryForm'), ready = $('ready');
  const showForm = () => { ready.hidden = true; form.hidden = false; };

  form.addEventListener('submit', e => {
    e.preventDefault();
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
    form.hidden = true; ready.hidden = false; $('readyTitle').focus();
    if (self === top) $('mailLink').click(); // inside a preview frame, wait for the visitor's click
  });
  for (const id of ['name', 'message']) $(id).addEventListener('input', () => $(id).setCustomValidity(''));

  $('edit').addEventListener('click', () => { showForm(); $('name').focus(); });
  $('copy').addEventListener('click', async () => {
    try { await navigator.clipboard.writeText($('mailText').value); $('copy').textContent = 'Copied'; }
    catch { $('mailText').select(); $('copy').textContent = 'Selected, now press copy'; }
  });
}
