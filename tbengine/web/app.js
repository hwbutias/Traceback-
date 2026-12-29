const {useState, useEffect, useRef, useCallback} = React;
const html = htm.bind(React.createElement);
const money = p => 'GHS ' + (p / 100).toLocaleString('en-GH', {minimumFractionDigits: p % 100 ? 2 : 0});
const when = s => new Date(s).toLocaleString('en-GB', {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'});
const TYPE = {real_failure: 'Real failure', temporary_hold: 'Temporary hold', delivered_unconfirmed: 'Delivered, not confirmed', undetermined: 'Not yet known'};
const CHANNEL = {atm_own: 'GCB ATM', atm_other: 'Other bank ATM', transfer_bank: 'Bank transfer', transfer_wallet: 'Mobile money', pos: 'Card at shop', ghqr: 'GhQR', online: 'Online payment'};
const STATUS = {auto_pending: 'Automatic refund scheduled', awaiting_approval: 'Needs approval', investigating: 'Needs investigation', claim_sent: 'Claim with other party', monitoring: 'Watching the hold', resolved: 'Closed'};
const DONE = {reversed_auto: 'Refunded automatically', reversed_staff: 'Refunded by staff', returned_by_bank: 'Returned by bank undo', hold_released: 'Hold released', proof_sent: 'Proof sent', declined: 'Declined'};
const state = c => c.status === 'resolved' ? DONE[c.resolution] : STATUS[c.status];
const tone = c => c.status === 'resolved' ? (c.resolution === 'declined' ? 'plain' : 'ok') : c.status === 'awaiting_approval' || c.status === 'investigating' ? 'bad' : 'warn';
const EVENT = {new_warning: 'New warning', case_left: 'Left unfinished', reversal_posted: 'Refund posted', customer_told: 'Customer told', case_opened: 'Case opened', case_closed: 'Case closed', diagnosed: 'Diagnosed', routed: 'Routed', claim_sent: 'Claim sent', merchant_told: 'Shop told', person_asked: 'Asked for a person', urgent: 'Urgent', partner_called: 'Other bank called', evidence_shared: 'Proof sent to another bank', evidence_held: 'Proof needs checking', called_back: 'Customer called', evidence_confirmed: 'Evidence confirmed', evidence_recorded: 'Evidence recorded', approval_refused: 'Approval refused', auto_stopped: 'Automatic refund stopped', escalated: 'Escalated', alarm: 'Alarm', alarm_reviewed: 'Alarm reviewed', mode_changed: 'Mode changed', signed_in: 'Signed in', signed_out: 'Signed out', sign_in_failed: 'Sign-in failed', verification_failed: 'Verification failed', handed_to_person: 'Handed to a person', high_priority: 'High priority', case_taken: 'Case taken', passed_on: 'Passed on', note_added: 'Note'};

async function api(path, body) {
  let r;
  try { r = await fetch('/api' + path, body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}); }
  catch { throw new Error('No connection to TraceBack. Check your internet and try again.'); }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(typeof j.detail === 'string' ? j.detail : 'The request was not accepted.');
  return j;
}
const BAND = {high: 'High', medium: 'Medium', normal: 'Normal'}, BTONE = {high: 'bad', medium: 'warn', normal: 'plain'};
const Pill = ({t, children}) => html`<span className=${'pill ' + (t || '')}>${children}</span>`;

function Flow({rows}) {
  const max = Math.max(...rows.map(r => r.payments)), W = 560, H = 190, bw = W / rows.length;
  const kinds = [['real_failure', '#b3372b'], ['temporary_hold', '#d99a1c'], ['delivered_unconfirmed', '#2c8a66'], ['undetermined', '#6b70b8']];
  const top = Math.max(...rows.map(r => kinds.reduce((a, [k]) => a + r[k], 0)), 1);
  return html`<div><svg viewBox=${`0 0 ${W} ${H + 40}`} role="img" aria-label="Problems found each day by type" style=${{width: '100%', marginTop: 8}}>
    ${rows.map((r, i) => { let y = H; const n = kinds.reduce((a, [k]) => a + r[k], 0);
      return html`<g key=${r.day}>${kinds.map(([k, c]) => { const h = r[k] / top * (H - 26); y -= h; return html`<rect key=${k} x=${i * bw + bw * .22} y=${y} width=${bw * .56} height=${Math.max(0, h - 1)} fill=${c}><title>${TYPE[k]}: ${r[k]}</title></rect>`; })}
        <text x=${i * bw + bw / 2} y=${y - 6} textAnchor="middle" fontSize="13" fontWeight="600" fill="#14211d">${n}</text>
        <text x=${i * bw + bw / 2} y=${H + 17} textAnchor="middle" fontSize="12.5" fill="#53645e">${r.day}</text>
        <text x=${i * bw + bw / 2} y=${H + 33} textAnchor="middle" fontSize="11.5" fill="#53645e">of ${r.payments}</text></g>`; })}</svg>
    <div className="row sm">${kinds.map(([k, c]) => html`<span key=${k} className="row" style=${{gap: 5}}><i style=${{width: 10, height: 10, background: c, borderRadius: 2}}></i>${TYPE[k]}</span>`)}</div></div>`;
}

// What a first-time visitor sees: one payment, with and without TraceBack. The minutes come from the engine
// and are checked by test_the_opening_comparison_matches_the_engine. The left side is our assumption.
const TWICE = [
  {key: 'kwame', tab: 'Transfer', what: 'Kwame sends GHS 200 to a wallet. He is debited, but the wallet gets nothing.',
    off: ['Nobody tells Kwame', 'He notices, then has to complain', 'Staff ask each company for its record'], offEnd: h => `About ${h} hours before the money is back`,
    on: [[15, 'Kwame gets a message: GCB is already checking'], [15, 'AI explains the wallet’s reply. An officer confirms it'], [30, 'The safety wait ends. A supervisor can approve']], onEnd: 'GHS 200 goes back, once', told: 15, back: 30},
  {key: 'akosua', tab: 'Shop payment', what: 'Akosua pays GHS 350 by card. The machine says failed, but she is debited.',
    off: ['The shop asks her to pay again', 'She pays twice, then has to complain', 'Staff ask the shop’s bank for its record'], offEnd: h => `About ${h} hours before it is sorted out`,
    on: [[20, 'The shop’s bank says the shop was paid'], [20, 'Akosua gets proof to show the shop'], [20, 'The shop is told too']], onEnd: 'She does not pay twice', told: 20},
  {key: 'ama', tab: 'ATM', what: 'Ama asks an ATM for GHS 500. She is debited, but no cash comes out.',
    off: ['Nobody tells Ama', 'She notices, then has to complain', 'Staff check the ATM’s record by hand'], offEnd: h => `About ${h} hours before the money is back`,
    on: [[10, 'The ATM’s own record shows the fault'], [10, 'Ama gets a message: her refund is coming'], [30, 'The safety wait ends and every check passes']], onEnd: 'GHS 500 goes back, once', told: 10, back: 30}];

function Intro({o, play, busy, phone, lab}) {
  const [i, setI] = useState(0), [n, setN] = useState(4), x = TWICE[i], story = o.stories.find(s => s.key === x.key), hours = Math.round(o.scores.manual_hours || 0);
  useEffect(() => { if (matchMedia('(prefers-reduced-motion: reduce)').matches) return; setN(0); let k = 0; const t = setInterval(() => { setN(++k); if (k > 3) clearInterval(t); }, 900); return () => clearInterval(t); }, [i]);
  const line = (k, time, text) => html`<li key=${k} className=${n > k ? 'in' : ''}>${time && html`<b>${time}</b>`}<span>${text}</span></li>`;
  return html`<section className="intro" aria-labelledby="intro"><div className="wrap">
    <div><h1 id="intro">Debited, but nothing arrived?</h1><p className="lead">TraceBack finds the failed payment, tells the customer first, and helps GCB return the money safely.</p></div>
    <div className="row" role="group" aria-label="Choose a payment">${TWICE.map((t, k) => html`<button key=${t.key} className="pick" aria-pressed=${k === i} onClick=${() => setI(k)}>${t.tab}</button>`)}</div>
    <p className="what">${x.what}</p>
    <div className="twice"><article className="off"><h2>Without TraceBack</h2><ul>${x.off.map((t, k) => line(k, '', t))}</ul><p className=${'end ' + (n > 3 ? 'in' : '')}>${hours ? x.offEnd(hours) : 'The customer has to wait'}</p></article>
      <article className="on"><h2>With TraceBack</h2><ul>${x.on.map(([m, t], k) => line(k, m + ' min', t))}</ul><p className=${'end ' + (n > 3 ? 'in' : '')}>${x.onEnd}</p></article></div>
    <div className="row"><button className="btn gold" disabled=${busy || !story} onClick=${() => story.played ? phone(story.customer) : play(story)}>See it on ${x.what.split(' ')[0]}’s phone</button><button className="pick" onClick=${lab}>Try to break it</button>
      <span className="sm">Prototype on made-up payments. The left side is our assumption, until GCB gives its real times. The right side comes from this demo.</span></div></div></section>`;
}

function Overview({o, open, play, busy, phone, me, called}) {
  return html`<${React.Fragment}>
    ${o.callbacks.length > 0 && html`<section className="card"><h2>Customers waiting for a call</h2><div className="stack" style=${{marginTop: 10}}>${o.callbacks.map(b => html`<${CallBack} key=${b.id} b=${b} me=${me} act=${called} open=${open}/>`)}</div></section>`}
    ${me.role && html`<h1 className="sr">Overview</h1>`}
    ${me.role && me.role !== 'manager' && html`<section className="card"><h2>Your work</h2><p>${me.role === 'agent' ? (o.callbacks.length ? `${o.callbacks.length} ${o.callbacks.length === 1 ? 'customer is' : 'customers are'} waiting for a call.` : 'No customer is waiting for a call.') : o.yours ? `${o.yours} ${o.yours === 1 ? 'case is' : 'cases are'} with you. ${o.yours_new} not started${o.yours_left ? `, ${o.yours_left} left unfinished` : ''}${o.yours_late ? `, ${o.yours_late} late` : ''}.` : 'Nothing is waiting for you.'}</p><p className="sm muted">You see only the work that is with you, and what you have already done.</p>${me.role !== 'agent' && o.yours > 0 && html`<button className="btn main" style=${{marginTop: 10}} onClick=${() => open(null)}>Open my work</button>`}</section>`}
    ${o.alarms > 0 && html`<div className="note" role="alert"><b>${o.alarms} ${o.alarms === 1 ? 'alarm needs' : 'alarms need'} a supervisor.</b> A later record does not agree with how the case ended. See “Help these customers first” below.</div>`}
    <section className="card kpis" aria-label="Key figures">
      <div><span className="muted">Returned to customers</span><strong>${money(o.returned)}</strong><span className="sm muted">${o.auto} automatic, ${o.staff} by staff</span></div>
      <div><span className="muted">Need a person now</span><strong>${o.needs_person}</strong><span className="sm muted">${o.high} high priority, ${o.high_untaken} not taken yet${o.high_late ? `, ${o.high_late} past one hour` : ''}. ${o.overdue} past deadline</span></div>
      <div><span className="muted">Typical time to tell customer</span><strong>${o.minutes_to_tell} min</strong><span className="sm muted">${o.found_first} of ${o.found_first + o.reported} cases found before the customer reported them</span></div>
      <div><span className="muted">Waiting on others</span><strong>${o.waiting_partner + o.holds}</strong><span className="sm muted">${o.waiting_partner} ${o.waiting_partner === 1 ? 'claim' : 'claims'}, ${o.holds} ${o.holds === 1 ? 'hold' : 'holds'}</span></div>
      <div><span className="muted">Problems found</span><strong>${o.scores.detection === null ? '–' : o.scores.detection + '%'}</strong><span className="sm muted">${o.scores.found} of ${o.scores.problems} planted in the synthetic data. Target 90%</span></div>
      <div><span className="muted">Typical time to return money</span><strong>${o.scores.hours === null ? '–' : o.scores.hours + ' h'}</strong><span className="sm muted">${o.scores.manual_hours ? `Assumed manual process: ${o.scores.manual_hours} h` : 'No baseline saved'}</span></div>
    </section>
    <section className="card"><h2>Play a failed payment</h2><p className="muted">Each one sends new messages through the same engine as the background traffic.</p>
      <div className="stories">${o.stories.map(s => html`<article className="story" key=${s.key}><h3>${s.title}</h3><p className="sm muted">${s.look}</p>
        <div className="row">${!s.played ? html`<button className="btn small main" disabled=${busy} onClick=${() => play(s)}>Play</button>`
          : s.case ? html`<button className="btn small" onClick=${() => open(s.case)}>${me.role ? 'Open case' : 'Open case (staff)'}</button>` : s.with ? html`<span className="sm muted">${s.with === 'Closed' ? 'Closed. No work for you.' : `With: ${s.with}`}</span>` : html`<span className="sm muted">${s.customer ? 'No case yet' : 'Sent. See “Helping other banks” below.'}</span>`}
          ${s.played && s.customer && html`<button className="btn small" onClick=${() => phone(s.customer)}>Phone</button>`}</div></article>`)}</div></section>
    ${o.shared.length > 0 && html`<section className="card"><h2>Helping other banks</h2><p className="muted sm">Their customer failed on GCB’s side. GCB holds the proof, so it sends it without being asked.</p>
      ${o.shared.map(s => html`<div className="ev" key=${s.id}><div className="row between"><b>${s.bank}: ${money(s.amount)} ${s.kind}</b><${Pill} t=${s.sent ? 'ok' : 'warn'}>${s.sent ? 'Proof sent' : 'Needs checking'}</${Pill}></div><span className="sm">${s.cause}. ${s.place}, ${when(s.at)}.</span><code>${s.evidence}</code></div>`)}</section>`}
    <div className="two"><section className="card"><h2>Problems found each day</h2><${Flow} rows=${o.flow}/></section>
      <div className="stack">${me.role && me.role !== 'agent' && html`<section className="card"><h2>Failure hotspots</h2>
        ${o.hotspots.length ? html`<div className="scroll" tabIndex="0" role="region" aria-label="Table 1, scrolls sideways"><table><thead><tr><th>Where</th><th className="num">Failing</th><th className="num">Normal</th></tr></thead><tbody>
          ${o.hotspots.map(h => html`<tr key=${h.kind + h.name}><td><b>${h.name}</b><div className="sm muted">${h.kind}, ${h.failures} of ${h.payments} payments</div></td><td className="num"><b>${Math.round(h.rate * 100)}%</b></td><td className="num">${Math.round(h.normal * 100)}%</td></tr>`)}</tbody></table></div>`
          : html`<p className="muted">Nothing is failing more than usual.</p>`}</section>`}
        <section className="card"><h2>${me.role && me.role !== 'manager' ? 'Do these first' : 'Help these customers first'}</h2>${o.queue.map(c => html`<button className="item" key=${c.id} onClick=${() => open(c.id)} style=${{padding: '10px 0'}}>
          <span className="row between"><b>${c.customer}</b><span>${money(c.amount)}</span></span><span className="row between sm"><span className="muted">${CHANNEL[c.channel]}${c.urgent ? ' · ' + c.urgent : ''}</span><${Pill} t=${BTONE[c.band]}>${BAND[c.band]} ${c.priority}</${Pill}></span></button>`)}
          ${!o.queue.length && html`<p className="muted">${me.role ? 'Nothing is waiting for you.' : `${o.needs_person} cases need a person. Sign in as staff to see who, and which ATMs and shops are failing.`}</p>`}</section></div></div></${React.Fragment}>`;
}

const LINE = {whatsapp: 'WhatsApp', app: 'the app', ussd: 'USSD', voice: 'the phone line'};
function CallBack({b, me, act, open}) {
  const [note, setNote] = useState('');
  return html`<div className="note warn"><div><b>${b.name}</b> asked for a person on ${LINE[b.channel]}, ${when(b.at)}.${b.verified ? '' : ' They did not pass the account check, so verify them first.'}</div>
    ${me.role === 'agent' && html`<${React.Fragment}><label className="sm" htmlFor=${'call' + b.id} style=${{display: 'block', marginTop: 8}}>What the customer said (goes to whoever has the case)</label><textarea id=${'call' + b.id} rows="2" maxLength="500" value=${note} onChange=${e => setNote(e.target.value)}></textarea></${React.Fragment}>`}
    <div className="row" style=${{marginTop: 8}}>${open && b.case && html`<button className="btn small" onClick=${() => open(b.case)}>Open case</button>`}${me.role === 'agent' ? html`<button className="btn small main" onClick=${() => act(b, note)}>I have called them</button>` : html`<span className="sm muted">Waiting for the call-centre agent.</span>`}</div></div>`;
}

// Hands finished work to the next person. The server decides who that can be.
function PassOn({c, me, busy, pass, leave}) {
  const [note, setNote] = useState(''), to = c.pass_to[0];
  useEffect(() => setNote(''), [c.id]);
  if (!to && !c.can_leave) return null;
  const boss = me.role === 'manager', who = (c.with || '').toLowerCase();
  return html`<section className="card"><h2>${boss ? 'Move this work' : c.can_leave ? 'Can’t finish, or finished your part?' : 'Pass it on'}</h2><p className="muted sm">${boss ? `It is with the ${who} now${c.can_leave ? ', who has started it' : ''}.` : `${c.can_leave ? `Leave it for another ${who} to continue. ` : ''}${to ? `If your part is done, pass it to the ${to.name.toLowerCase()}. ` : ''}The deadline does not stop.`}</p>
    <label className="sm" htmlFor="pass" style=${{display: 'block', marginTop: 10}}>${boss ? 'Why you are moving it (required)' : 'What you did, and what is left to do (required)'}</label><textarea id="pass" rows="2" maxLength="500" value=${note} onChange=${e => setNote(e.target.value)}></textarea>
    <div className="row">${c.can_leave && html`<button className="btn" disabled=${busy || !note.trim()} onClick=${() => leave(note)}>Leave it for another ${who}</button>`}${to && html`<button className="btn" disabled=${busy || !note.trim()} onClick=${() => pass(to, note)}>${boss ? 'Move' : 'Pass'} to the ${to.name.toLowerCase()}</button>`}</div></section>`;
}

function Brief({c, me, tell}) {
  const [ai, setAi] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => setAi(''), [c.id, c.status]);
  const ask = async () => { setBusy(true); try { setAi((await api(`/cases/${c.id}/summary`, {})).text); } catch (e) { tell(e.message, 1); } setBusy(false); };
  return html`<section className="card"><div className="row between"><h2>Case brief</h2>${c.ai_brief && me.role && html`<button className="btn small" disabled=${busy} onClick=${ask}>${busy ? 'Writing…' : 'Shorten with Gemini'}</button>`}</div>
    ${ai && html`<div className="note" style=${{margin: '10px 0'}}>${ai}<div className="sm muted">Written by Gemini from the lines below. Check it against them.</div></div>`}
    <dl className="brief">${c.brief.map(x => html`<div key=${x.name}><dt>${x.name}</dt><dd>${x.text}<span className="sm muted">Source: ${x.source}</span></dd></div>`)}</dl></section>`;
}

function Detail({id, me, tick, changed, tell, signIn}) {
  const [c, set] = useState(null), [note, setNote] = useState(''), [memo, setMemo] = useState(''), [busy, setBusy] = useState(false);
  const load = useCallback(() => api(`/cases/${id}`).then(set).catch(e => set({id, gone: e.message})), [id, me.role, tick]);
  useEffect(() => { load(); }, [load]); useEffect(() => { setNote(''); setMemo(''); }, [id]);
  if (!c || c.id !== id) return html`<div className="card muted">Loading case…</div>`;
  if (c.gone) return html`<div className="card muted" role="status">${c.gone}</div>`;
  const save = async () => { setBusy(true); try { await api(`/cases/${id}/note`, {text: memo}); setMemo(''); tell('Note saved.'); } catch (e) { tell(e.message, 1); } setBusy(false); changed(); };
  const act = async (a, extra = {}) => { setBusy(true); try { await api(`/cases/${id}/${a}`, {reason: note, ...extra}); tell('Saved to the audit log.'); setNote(''); } catch (e) { tell(e.message, 1); } setBusy(false); changed(); };
  const soft = c.evidence.filter(e => !e.hard && e.reason !== 'UNKNOWN' && e.source === 'proof');
  const decider = c.yours && (me.role === 'officer' || me.role === 'supervisor');
  const leave = async text => { setBusy(true); try { await api(`/cases/${id}/leave`, {note: text}); tell('Left for a colleague to continue.'); } catch (e) { tell(e.message, 1); } setBusy(false); changed(); };
  const pass = async (to, text) => { setBusy(true); try { await api(`/cases/${id}/pass`, {to: to.role, note: text}); tell(`Passed to the ${to.name.toLowerCase()}.`); } catch (e) { tell(e.message, 1); } setBusy(false); changed(); };
  const mine = c.supplied_by.includes(me.name), second = c.supplied_by.length > 0;
  const person = c.status === 'awaiting_approval' || c.status === 'investigating' || (c.status === 'monitoring' && c.escalated), big = me.role !== 'supervisor' && c.amount > c.supervisor_above;
  return html`<div className="stack"><section className="card verdict"><div className="row"><${Pill} t=${c.type}>${TYPE[c.type]}</${Pill}><${Pill} t=${tone(c)}>${state(c)}</${Pill}>${c.escalated && html`<${Pill} t="bad">Past deadline</${Pill}>`}${c.pickup_missed && html`<${Pill} t="bad">Not taken in time</${Pill}>`}<span className="muted sm">${c.id}</span></div>
      <h1>${c.customer}: ${money(c.amount)}</h1><p>${c.cause}.</p>
      <p className="sm muted">${c.basis === 'model' ? `AI suggestion, ${Math.round(c.confidence * 100)}% confident. It cannot support a refund.` : c.confidence ? (c.evidence.some(e => e.hard && e.source === 'proof') ? `Based on hard evidence, ${Math.round(c.confidence * 100)}% confident.` : `Based on a message that still needs confirming, ${Math.round(c.confidence * 100)}% confident.`) : 'The evidence does not settle it yet.'}</p>
      ${c.flags.filter(f => f !== c.alarm).map(f => html`<div className="note warn" key=${f}>${f}</div>`)}
      ${c.left && c.with && html`<div className="note warn"><b>Left unfinished.</b> Take it to continue. ${c.left}</div>`}
      ${c.status === 'auto_pending' && html`<div className="note ok">All checks passed. ${money(c.refund_due)} will be returned at ${when(c.execute_at)}, unless the bank's own undo arrives first.</div>`}
      <dl className="facts">${[['Channel', CHANNEL[c.channel]], ['Where', c.debit.terminal], ['Time', when(c.at)], ['Reference', c.debit.ref], ['With', c.with || 'Nobody. It is closed'], ['Team', c.owner], ['Deadline', c.deadline && c.status !== 'resolved' ? when(c.deadline) : 'None'], ['Refund owed by', html`${when(c.refund_by)}<span className="sm muted" style=${{display: 'block'}}>${c.refund_source}</span>`], ['Account', c.customer_info.account], ['Working on it', c.assigned || (c.pickup_by ? `Nobody yet. Take by ${when(c.pickup_by)}` : 'Nobody yet')], ['Warning points', `${c.risk} of 100`], ['Priority', `${BAND[c.band]}, ${c.priority} of 100`]].map(([k, v]) => html`<div key=${k}><dt>${k}</dt><dd>${v}</dd></div>`)}</dl>
      ${c.status !== 'resolved' && decider && c.assigned !== me.name && html`<div><button className="btn" disabled=${busy} onClick=${() => act('take')}>${c.assigned ? 'Move this case to me' : 'Take this case'}</button></div>`}</section>
    ${c.alarm && html`<section className="card act alarm"><h2>Alarm: ${c.alarm}</h2><p>${c.resolution === 'proof_sent' ? 'We told the customer the payment went through, but the bank has now returned the money.' : c.resolution === 'declined' ? 'We declined this refund, but the bank has now returned the money.' : 'The customer may have been paid twice.'} TraceBack does not take money back by itself.</p>
      ${me.role === 'supervisor' ? html`<${React.Fragment}><label className="sm" htmlFor="alarm" style=${{display: 'block', marginTop: 10}}>What you found and what was done (required)</label><textarea id="alarm" rows="2" value=${note} onChange=${e => setNote(e.target.value)}></textarea><button className="btn main" disabled=${busy || !note.trim()} onClick=${() => act('review')}>Mark as reviewed</button></${React.Fragment}>` : html`<p className="muted sm" style=${{marginTop: 8}}>A supervisor must review this.</p>`}</section>`}
    ${c.callback && html`<${CallBack} b=${c.callback} me=${me} act=${async (b, note) => { try { await api(`/callbacks/${b.id}/done`, {note}); tell('Saved to the audit log.'); } catch (e) { tell(e.message, 1); } changed(); }}/>`}
    <${Brief} c=${c} me=${me} tell=${tell}/>
    ${c.status === 'claim_sent' && c.escalated && html`<section className="card act"><h2>${c.debit.partner} has not replied</h2><p>Call its dispute desk: <b>${c.desk || 'no number saved'}</b> <span className="muted sm">(placeholder number)</span></p>
      ${decider ? html`<${React.Fragment}><label className="sm" htmlFor="desk" style=${{display: 'block', marginTop: 10}}>Who you spoke to and what they said (required)</label><textarea id="desk" rows="2" value=${note} onChange=${e => setNote(e.target.value)}></textarea><button className="btn main" disabled=${busy || !note.trim()} onClick=${() => act('chase')}>Record the call</button></${React.Fragment}>`
        : html`<p className="muted sm" style=${{marginTop: 8}}>${`The ${(c.with || 'officer').toLowerCase()} must call and record it.`}</p>`}</section>`}
    ${person && !decider && html`<section className="card"><h2>With the ${c.with.toLowerCase()}</h2><p className="muted" style=${{marginTop: 4}}>${me.role === 'manager' ? 'You can move this work or add a note. Managers cannot approve refunds or record evidence.' : mine ? 'You supplied the proof, so a different person must approve this refund. You can look, but the next step is theirs.' : 'You can look, but the next step is theirs.'}</p></section>`}
    ${person && decider && html`<section className="card act"><h2>${c.status === 'awaiting_approval' ? `Return ${money(c.refund_due)}?` : 'What do the source records show?'}</h2>
      ${c.status === 'awaiting_approval' && c.why_not_auto.length > 0 && html`<p className="muted sm">Not automatic because: ${c.why_not_auto.join('; ')}</p>`}
      ${c.status === 'awaiting_approval' && second && html`<div className="note warn" style=${{marginTop: 10}}>${mine ? 'You supplied the proof, so a different person must approve this refund.' : `${c.supplied_by.join(', ')} supplied the proof. You are the second person, so check it before you approve.`}</div>`}
      ${soft.map(e => html`<div className="note warn" key=${e.id} style=${{marginTop: 10}}><div>${e.read_by === 'rules' ? 'This message lost its reference and was matched by place, amount and time.' : `AI read this message as “${e.reason.replaceAll('_', ' ').toLowerCase()}”, ${Math.round(e.read_confidence * 100)}% confident.`}</div><code>${e.raw}</code><div style=${{marginTop: 8}}><button className="btn small" disabled=${busy} onClick=${() => act('confirm', {evidence_id: e.id})}>Confirm this is right</button></div></div>`)}
      <label className="sm" htmlFor="note" style=${{display: 'block', marginTop: 10}}>${c.status === 'awaiting_approval' ? 'Note (required to decline)' : 'What you checked (required)'}</label>
      <textarea id="note" rows="2" value=${note} onChange=${e => setNote(e.target.value)} placeholder="For example: cash count sheet shows GHS 500 over"></textarea>
      <div className="row">${c.status === 'awaiting_approval' ? html`<button className="btn main" disabled=${busy || (second && mine && c.supplied_by.length === 1)} onClick=${() => act('approve')}>Approve refund</button>${second && !mine && html`<button className="btn" disabled=${busy || !note.trim()} onClick=${() => act('check', {outcome: 'failed'})}>Record my own check</button>`}`
        : html`<${React.Fragment}><button className="btn main" disabled=${busy || !note.trim()} onClick=${() => act('check', {outcome: 'failed'})}>Records show it failed</button><button className="btn" disabled=${busy || !note.trim()} onClick=${() => act('check', {outcome: 'delivered'})}>Records show it completed</button></${React.Fragment}>`}
        <button className="btn" disabled=${busy || big || !note.trim()} onClick=${() => act('decline')}>Decline</button></div>${big && html`<p className="sm muted" style=${{marginTop: 8}}>Above ${money(c.supervisor_above)}, only a supervisor can approve or decline.</p>`}</section>`}
    <${PassOn} c=${c} me=${me} busy=${busy} pass=${pass} leave=${leave}/>
    <div className="two"><div className="stack"><section className="card"><h2>Evidence</h2>${c.evidence.map(e => html`<div className="ev" key=${e.id}><div className="row between"><b className="sm">${e.read_by === 'staff' ? `Checked by ${e.confirmed_by}` : {switch: 'Card and payment switch', proof: c.debit.partner, core: 'Core banking', claim: 'Reply to our claim'}[e.source]}</b><span className="sm muted">${when(e.arrives)}</span></div><code>${e.raw}</code><div className="row"><${Pill} t=${e.hard ? 'ok' : 'warn'}>${!e.hard ? 'Needs confirming' : e.source === 'proof' ? 'Hard evidence' : 'Exact match'}</${Pill}><span className="sm muted">${e.reason.replaceAll('_', ' ').toLowerCase()} · read by ${{rules: 'rules', model: 'AI', llm: 'Gemini', staff: 'staff'}[e.read_by]}</span></div></div>`)}${!c.evidence.length && html`<p className="muted">Nothing has arrived.</p>`}</section>
        ${c.checks.length > 0 && html`<section className="card"><h2>Money checks</h2><p className="sm muted">Fixed rules. AI confidence is not one of them.</p><ul className="checks">${c.checks.map(k => html`<li key=${k.name}><span className=${'mark ' + (k.ok ? 'y' : 'n')} aria-label=${k.ok ? 'Passed' : 'Failed'}>${k.ok ? '✓' : '✕'}</span><span>${k.name}<div className="sm muted">${k.detail}</div></span></li>`)}</ul></section>`}</div>
      <div className="stack"><section className="card"><h2>Messages sent</h2>${c.messages.map(m => html`<div className="msg" key=${m.id}>${m.body}<div className="sm muted">${{whatsapp: 'WhatsApp', sms: 'SMS', voice: 'Voice call', merchant: 'To the shop, through its acquirer'}[m.channel]}, ${m.language === 'tw' ? 'Twi draft' : 'English'}, ${when(m.at)}</div></div>`)}${!c.messages.length && html`<p className="muted">No message sent.</p>`}</section>
        <section className="card"><h2>Notes</h2><p className="sm muted">For staff only. A note is never proof.</p>${c.notes.map((n, i) => html`<div className="msg" key=${i}>${n.text}<div className="sm muted">${n.by}, ${when(n.at)}</div></div>`)}${me.role ? html`<div className="act-note"><textarea aria-label="New note" rows="2" maxLength="500" value=${memo} onChange=${e => setMemo(e.target.value)}></textarea><button className="btn small" disabled=${busy || !memo.trim()} onClick=${save}>Add note</button></div>` : !c.notes.length && html`<p className="muted">No notes.</p>`}</section>
        ${c.risk_why.length > 0 && html`<section className="card"><h2>Warning points: ${c.risk}</h2><p className="sm muted">A warning asks a person to look first. It never refuses a claim.</p><ul className="checks">${c.risk_why.map(p => html`<li key=${p.name}><b>${p.points}</b><span>${p.name}</span></li>`)}</ul></section>`}
        <section className="card"><h2>Why this priority</h2><p className="sm muted">Changes the order of work, never whether a claim is paid.</p><ul className="checks">${c.priority_why.map(p => html`<li key=${p.name}><b>${p.points}</b><span>${p.name}<div className="sm muted">${p.detail}</div></span></li>`)}</ul></section></div></div>
    <section className="card"><h2>History</h2><ol className="time">${c.timeline.map((t, i) => html`<li key=${i}><time>${when(t.at)}</time><div><b>${EVENT[t.event] || t.event}</b> · ${t.text}<div className="sm muted">${t.actor}</div></div></li>`)}</ol></section></div>`;
}

// On a phone the list sits above the details, so move down to what was just opened.
const scrollToEl = q => { const x = document.querySelector(q); if (x) window.scrollTo(0, x.getBoundingClientRect().top + scrollY - document.querySelector('.top').offsetHeight - 12); };

function Cases({sel, setSel, me, tick, changed, tell, signIn}) {
  const [view, setView] = useState(sel ? 'all' : 'person'), tabs = {agent: [['person', 'To do'], ['done', 'Done']], supervisor: [['person', 'To do'], ['done', 'Done']], officer: [['person', 'To do'], ['auto', 'Automatic'], ['waiting', 'Waiting'], ['done', 'Done']], manager: [['person', 'Needs a person'], ['auto', 'Automatic'], ['waiting', 'Waiting'], ['closed', 'Closed'], ['all', 'All']]}[me.role] || [], [q, setQ] = useState(''), [d, set] = useState({cases: [], total: 0});
  useEffect(() => { let live = true; api(`/cases?view=${view}&q=${encodeURIComponent(q)}`).then(r => { if (live) { set(r); if (!sel && r.cases[0]) setSel(r.cases[0].id); } }).catch(e => tell(e.message, 1)); return () => { live = false; }; }, [view, q, tick, me.role]);
  return html`<div className="work">${!sel && html`<h1 className="sr">${me.role === 'manager' ? 'Cases' : 'My work'}</h1>`}<section className="card list" aria-label="Case list"><div className="tabs">${tabs.map(([k, l]) => html`<button key=${k} aria-pressed=${view === k} onClick=${() => setView(k)}>${l}</button>`)}</div>
    <input className="find" aria-label="Find a case" placeholder="Name, phone, case or bank reference" value=${q} onChange=${e => setQ(e.target.value)}/>
    <div className="items">${d.cases.map(c => html`<button className="item" key=${c.id} aria-current=${c.id === sel} onClick=${() => { setSel(c.id); if (innerWidth <= 1100) setTimeout(() => scrollToEl('.verdict'), 350); }}><span className="row between"><b>${c.customer}</b><span>${money(c.amount)}</span></span><span className="row between sm"><span className="muted">${CHANNEL[c.channel]} · ${when(c.at)}</span><span className="score" title="Priority">${BAND[c.band]} ${c.priority}</span></span><span className="row" style=${{marginTop: 4}}><${Pill} t=${c.type}>${TYPE[c.type]}</${Pill}>${c.alarm && html`<${Pill} t="bad">Alarm</${Pill}>`}${c.escalated && c.status !== 'resolved' && html`<${Pill} t="bad">Late</${Pill}>`}${c.pickup_missed && html`<${Pill} t="bad">Not taken</${Pill}>`}${me.role === 'manager' && c.with && html`<span className="sm muted">${c.with}</span>`}${c.left && c.with && html`<${Pill} t="warn">Left unfinished</${Pill}>`}${me.role !== 'manager' && c.assigned === me.name && html`<span className="sm muted">You are working on it</span>`}</span></button>`)}
      ${!d.cases.length && html`<p className="muted" style=${{padding: 16}}>${q ? `No case matches “${q}”. Try a name, phone number, case or bank reference.` : view === 'person' && me.role !== 'manager' ? 'Nothing is waiting for you.' : 'No cases here.'}</p>`}${d.total > 100 && html`<p className="sm muted" style=${{padding: 16}}>Showing 100 of ${d.total}. Search to narrow.</p>`}</div></section>
    ${q && !d.cases.length ? null : sel ? html`<${Detail} id=${sel} me=${me} tick=${tick} changed=${changed} tell=${tell} signIn=${signIn}/>` : html`<div className="card muted">Choose a case.</div>`}</div>`;
}

// Reads aloud: recorded clips for Twi, the browser's own voice for English.
// One player for every clip: phones only allow sound that a tap started, so wake() runs inside the tap.
const player = new Audio(), SILENCE = 'data:audio/wav;base64,' + btoa(atob('UklGRkQDAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YSADAAA=') + '\x80'.repeat(800));
let turn = 0;
function quiet() { turn++; player.onended = player.onerror = null; player.pause(); if (window.speechSynthesis) speechSynthesis.cancel(); }
function wake() { quiet(); player.src = SILENCE; player.play().catch(() => {}); }
// Loads every clip before the first word. A missing clip must never be skipped: "aduonu enum" (25) would be heard as "enum" (5).
async function twi(files, failed) {
  const mine = turn, urls = [], stop = t => { urls.forEach(u => URL.revokeObjectURL(u)); if (t && mine === turn) { quiet(); failed(t); } };
  const lost = 'The voice could not play. Read the message, or tap to hear it again.';
  try {
    if (!files.length) throw 0;
    const got = await Promise.all(files.map(async f => { const r = await fetch('/web/twi/' + f, {signal: AbortSignal.timeout(15000)}); if (!r.ok) throw 0; return r.blob(); }));
    if (mine !== turn) return;
    got.forEach(b => urls.push(URL.createObjectURL(b)));
  } catch { return stop(lost); }
  const next = i => {
    if (mine !== turn || i === urls.length) return stop();
    player.onended = () => next(i + 1); player.onerror = () => stop(lost);
    player.src = urls[i]; player.play().catch(() => stop(lost));
  };
  next(0);
}
function aloud(text, lang, clips, options, failed) {
  if (lang === 'tw') { wake(); return twi(clips || [], failed); }
  quiet();
  if (!window.speechSynthesis) return;
  const menu = (options || []).map((o, i) => ` ${o.replace(' · ', ', ')}, press ${i + 1}.`).join('') + (options && options.length ? ' To hear this again, press 8.' : '');
  const u = new SpeechSynthesisUtterance((text + menu).replace(/GHS ([\d,.]*\d)/g, '$1 cedis').replace(/ ?Ref TB-\d+\./g, '')); u.lang = 'en-GB'; u.rate = .95; speechSynthesis.speak(u);
}

// Records up to 4 seconds and returns a 16-bit WAV. Nothing is kept on the phone.
function toWav(buf) {
  const a = buf.getChannelData(0), v = new DataView(new ArrayBuffer(44 + a.length * 2)), s = (o, t) => [...t].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  s(0, 'RIFF'); v.setUint32(4, 36 + a.length * 2, true); s(8, 'WAVEfmt '); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, buf.sampleRate, true); v.setUint32(28, buf.sampleRate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); s(36, 'data'); v.setUint32(40, a.length * 2, true);
  a.forEach((x, i) => v.setInt16(44 + i * 2, Math.max(-1, Math.min(1, x)) * 32767, true));
  return new Blob([v], {type: 'audio/wav'});
}
async function decode(blob) {
  const data = await blob.arrayBuffer();
  try { return await new OfflineAudioContext(1, 1, 16000).decodeAudioData(data.slice(0)); }
  catch { return new OfflineAudioContext(1, 1, 48000).decodeAudioData(data); }
}

function Mic({session, send, busy}) {
  const [st, setSt] = useState('idle'), [r, setR] = useState(null), [misses, setMisses] = useState(0), rec = useRef(), alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; if (rec.current && rec.current.state === 'recording') rec.current.stop(); }; }, []);
  const fail = t => { setSt('idle'); setR({err: t}); };
  const start = async () => {
    if (!navigator.mediaDevices || !window.MediaRecorder) return fail('This browser cannot record. Please use the buttons.');
    quiet(); setR(null); setSt('asking');
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({audio: {channelCount: 1, echoCancellation: true, noiseSuppression: true}}); }
    catch { return alive.current && fail('I cannot use the microphone. Allow it in your browser settings, or use the buttons.'); }
    const free = () => stream.getTracks().forEach(t => t.stop());
    if (!alive.current) return free();
    const m = rec.current = new MediaRecorder(stream), parts = [];
    m.ondataavailable = e => parts.push(e.data);
    m.onstop = async () => {
      free(); clearTimeout(m.timer); if (!alive.current) return; setSt('checking');
      try {
        const res = await fetch('/api/voice/' + session, {method: 'POST', headers: {'Content-Type': 'audio/wav'}, body: toWav(await decode(new Blob(parts, {type: m.mimeType})))});
        const x = await res.json(); if (!alive.current) return;
        if (!res.ok) return fail(typeof x.detail === 'string' ? x.detail : 'That did not work. Please use the buttons.');
        setSt('idle'); setR(x); setMisses(n => x.heard ? 0 : n + 1);
      } catch { if (alive.current) fail('That did not work. Please try again or use the buttons.'); }
    };
    m.start(); m.timer = setTimeout(() => m.state === 'recording' && m.stop(), 4000); setSt('on');
  };
  return html`<div className="mic" aria-live="polite">${r && r.heard ? html`<${React.Fragment}><div>I heard <b lang="tw">${r.heard}</b>. Is that right?</div><div className="row"><button className="btn main" disabled=${busy} onClick=${() => { send(r.say, r.heard); setR(null); }}>Yes, that’s right</button><button className="btn" onClick=${start}>Try again</button></div></${React.Fragment}>`
    : html`<${React.Fragment}><button className=${'btn ' + (st === 'on' ? 'rec' : '')} disabled=${busy || st === 'asking' || st === 'checking'} onClick=${() => st === 'on' ? rec.current.stop() : start()}>${{idle: 'Speak Twi', asking: 'Allow the microphone…', on: 'Listening… tap when done', checking: 'Checking…'}[st]}</button>
      <div className="sm muted">${r ? r.err || (misses >= (r.tries || 2) ? 'Still not sure. Please use the buttons or type.' : r.silent ? 'I did not hear anything. Please try again.' : 'I am not sure what you said. Please try again.') : 'Say aane, daabi or boa me. Your voice is not saved.'}</div></${React.Fragment}>`}</div>`;
}

function EnglishMic({send, busy}) {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  const [st, setSt] = useState('idle'), [heard, setHeard] = useState(''), [err, setErr] = useState(''), rec = useRef();
  useEffect(() => () => { if (rec.current) { rec.current.onresult = rec.current.onerror = rec.current.onend = null; rec.current.abort(); } }, []);
  if (!Rec) return html`<div className="mic sm muted">This browser cannot listen in English. Please type instead.</div>`;
  const start = () => {
    const r = rec.current = new Rec(); r.lang = 'en-GB'; r.interimResults = false; let got = false;
    r.onresult = e => { got = true; setHeard(e.results[0][0].transcript.slice(0, 300)); };
    r.onerror = e => { got = true; setErr(e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'I cannot use the microphone. Allow it in your browser settings, or type.' : 'I did not catch that. Please try again or type.'); };
    r.onend = () => { setSt('idle'); if (!got) setErr('I did not hear anything. Please try again.'); };
    quiet(); setHeard(''); setErr(''); setSt('on');
    try { r.start(); } catch { setSt('idle'); setErr('I cannot listen right now. Please type.'); }
  };
  return html`<div className="mic" aria-live="polite">${heard ? html`<${React.Fragment}><div>I heard “<b>${heard}</b>”. Is that right?</div><div className="row"><button className="btn main" disabled=${busy} onClick=${() => { send(heard); setHeard(''); }}>Yes, that’s right</button><button className="btn" onClick=${start}>Try again</button></div></${React.Fragment}>`
    : html`<${React.Fragment}><button className=${'btn ' + (st === 'on' ? 'rec' : '')} disabled=${busy} onClick=${() => st === 'on' ? rec.current.stop() : start()}>${st === 'on' ? 'Listening… tap when done' : 'Speak English'}</button><div className="sm muted">${err || 'Say what went wrong. Your browser’s own speech service turns it into text.'}</div></${React.Fragment}>`}</div>`;
}

// Sends a key at once, except while the customer is entering the 4 account digits.
function Keypad({digits, send, busy}) {
  const [typed, setTyped] = useState(''), timer = useRef();
  useEffect(() => () => clearTimeout(timer.current), []);
  const press = k => { quiet(); clearTimeout(timer.current); const all = typed + k;
    if (all.length >= digits) { setTyped(''); return send(all); }
    setTyped(all); timer.current = setTimeout(() => { setTyped(''); send(all); }, 2500); };
  return html`<div className="keys" role="group" aria-label="Number pad">${digits > 1 && html`<div className="typed" aria-live="polite">${typed || 'Enter 4 digits'}</div>`}${[1, 2, 3, 4, 5, 6, 7, 8, 9, '', 0].map((k, i) => k === '' ? html`<span key=${i}></span>` : html`<button key=${i} type="button" disabled=${busy} onClick=${() => press(String(k))}>${k}</button>`)}</div>`;
}

function Phones({start, tick, changed, tell}) {
  const [net, setNet] = useState('MTN');
  useEffect(() => { if (start) setTimeout(() => { const x = document.querySelector('.phone'); if (x && innerWidth < 900) window.scrollTo(0, x.getBoundingClientRect().top + scrollY - document.querySelector('.top').offsetHeight - 70); }, 250); }, []);
  const [people, setPeople] = useState([]), [who, setWho] = useState(start || 'C0000'), [ch, setCh] = useState(null), [log, setLog] = useState([]), [last, setLast] = useState(null), [text, setText] = useState(''), [busy, setBusy] = useState(false);
  const end = useRef();
  useEffect(() => { api('/customers').then(setPeople).catch(e => tell(e.message, 1)); }, [tick]);
  const p = people.find(x => x.id === who);
  const channel = ch || (p ? {whatsapp: 'whatsapp', sms: 'ussd', voice: 'voice'}[p.contact] : 'whatsapp');
  useEffect(() => { setLog([]); setLast(null); return quiet; }, [who, channel]);
  useEffect(() => { if (end.current) end.current.scrollTop = end.current.scrollHeight; }, [log, people, who]);
  if (!p) return html`<div className="card muted">Loading phones…</div>`;
  const listen = m => html`<button type="button" className="btn small listen" onClick=${() => aloud(m.body, m.language, m.clips, [], t => tell(t, 1))}>Listen</button>`;
  const hear = r => { if (channel === 'voice') aloud(r.text, r.language, r.clips, r.options, t => tell(t, 1)); };
  const send = async (t, shown, debit, answer) => { setBusy(true); const first = !last || last.end; setText(''); if (channel === 'voice') wake();
    try { const r = await api('/chat', first ? {customer: who, channel, debit: debit || '', answer: answer || 0} : {session: last.session, text: t}); setLog(l => [...(first && last ? [] : l), ...(first ? [] : [{me: 1, t: shown || t}]), {t: r.text}]); setLast(r); hear(r); changed(); }
    catch (e) { tell(e.message, 1); } setBusy(false); };
  const cls = {whatsapp: '', app: 'app', ussd: 'basic', voice: 'call'}[channel], going = last && !last.end, call = channel === 'voice' && !last && p.messages.filter(m => m.channel === 'voice').pop();
  return html`<${React.Fragment}><h1 className="sr">Customer phones</h1><p className="note warn sm" style=${{margin: '0 0 14px'}}><b>These are pretend customers’ own phones.</b> The demo lets you hold each one to see what that customer sees. In real life, only the customer could see their own phone.</p><div className="phones"><section className="card people" aria-label="Demo customers">${people.map(x => html`<button key=${x.id} aria-current=${x.id === who} onClick=${() => { setWho(x.id); setCh(null); }}><b>${x.name}</b><div className="sm muted">${x.language === 'tw' ? 'Twi' : 'English'} · ${{whatsapp: 'WhatsApp', sms: 'Basic phone, SMS', voice: 'Prefers calls'}[x.contact]}${x.messages.length ? ` · ${x.messages.length} message${x.messages.length > 1 ? 's' : ''}` : ''}</div></button>`)}</section>
    <div><div className="row" style=${{marginBottom: 12}}>${[['whatsapp', 'WhatsApp'], ['app', 'GCB app'], ['ussd', 'USSD'], ['voice', 'Phone call']].map(([k, l]) => html`<button key=${k} className=${'btn small ' + (channel === k ? 'main' : '')} aria-pressed=${channel === k} onClick=${() => setCh(k)}>${l}</button>`)}</div>
      ${channel === 'ussd' && html`<div className="row sm" role="group" aria-label="Mobile network" style=${{marginBottom: 12}}><span className="muted">Network</span>${['MTN', 'Telecel', 'AT'].map(n => html`<button key=${n} className="btn small" aria-pressed=${net === n} disabled=${busy} onClick=${() => { setNet(n); setLog([]); setLast(null); }}>${n}</button>`)}</div>`}
      <div className=${'phone' + (channel === 'voice' && going ? ' tall' : '')}><div className=${'screen ' + cls}><div className="phead"><b>${{whatsapp: 'GCB WhatsApp (simulated)', app: 'GCB app (simulated)', ussd: `*422# on ${net} (simulated)`, voice: going ? 'On call (simulated)' : 'GCB phone line (simulated)'}[channel]}</b><div className="sm">${p.name}</div></div>
        <div className="thread" ref=${end} aria-live="polite">${channel === 'ussd' ? (last ? html`<div>${last.text + last.options.map((o, i) => `\n${i + 1}. ${o}`).join('')}</div>` : html`<div>${p.messages.filter(m => m.channel === 'sms').map(m => `SMS ${when(m.at)}\n${m.body}\n\n`).join('') || 'No messages.'}</div>`)
          : html`<${React.Fragment}>${channel === 'app' && !going && html`<div className="pays"><b className="sm">Recent payments</b>${p.payments.map(x => html`<div className="pay" key=${x.id}><div className="row between"><b>${money(x.amount)}</b><${Pill} t=${x.tone}>${x.label}</${Pill}></div><div className="row between sm"><span className="muted">${CHANNEL[x.channel]}, ${when(x.at)}</span><button className="btn small" disabled=${busy} onClick=${() => send('', '', x.id)}>Report</button></div></div>`)}${!p.payments.length && html`<span className="sm muted">No payments yet.</span>`}</div>`}${p.messages.filter(m => channel === 'app' || m.channel === channel).map(m => html`<div className="bub" key=${m.id}>${m.body}<time>${channel === 'voice' ? 'We called, ' : ''}${when(m.at)}</time>${(m.language === 'en' || m.clips.length > 0) && listen(m)}</div>`)}${log.map((m, i) => html`<div className=${'bub ' + (m.me ? 'me' : '')} key=${'l' + i}>${m.t}</div>`)}
            ${going && last.options.length > 0 && html`<div className="opts">${last.options.map((o, i) => html`<button key=${i} disabled=${busy} onClick=${() => send(channel === 'voice' ? String(i + 1) : o)}>${channel === 'voice' ? `${i + 1}  ` : ''}${o}</button>`)}</div>`}</${React.Fragment}>`}</div>
        ${last && last.handoff && html`<p className="note warn sm" role="status" style=${{margin: 10}}>Demo: no real call is made. ${p.name} is now on the staff call list, under “Customers waiting for a call”.</p>`}
        ${channel === 'voice' && going && html`<${React.Fragment}><${Keypad} key=${last.session + last.digits} digits=${last.digits} send=${send} busy=${busy}/><div className="row lang"><button className="btn small" onClick=${() => hear(last)}>Hear again</button><button className="btn small" onClick=${() => { quiet(); setLast(null); setLog([]); }}>Hang up</button></div></${React.Fragment}>`}
        ${call && html`<div className="ring"><b>GCB is calling ${p.name}</b><div className="sm">They answer, press 1 and listen.</div><button className="btn main" disabled=${busy} onClick=${() => send('', '', '', call.id)}>Answer the call</button></div>`}
        ${going && last.can_speak && html`<${React.Fragment}><div className="row lang" role="group" aria-label="Language">${[['en', 'English'], ['tw', 'Twi']].map(([k, l]) => html`<button key=${k} className="btn small" aria-pressed=${last.language === k} disabled=${busy || last.language === k} onClick=${() => send(l)}>${l}</button>`)}</div>
          ${last.language === 'tw' ? html`<${Mic} key=${last.session + log.length} session=${last.session} send=${send} busy=${busy}/>` : html`<${EnglishMic} key=${last.session + log.length} send=${send} busy=${busy}/>`}</${React.Fragment}>`}
        ${going ? html`<form className="say" onSubmit=${e => { e.preventDefault(); if (text.trim()) send(text); }}><input aria-label="Reply" value=${text} disabled=${busy} onChange=${e => setText(e.target.value)} placeholder=${channel === 'ussd' ? 'Enter a number' : channel === 'voice' ? 'Press a key or type' : 'Message'}/><button className="btn main">Send</button></form>`
          : html`<div className="say"><button className="btn main" style=${{flex: 1}} disabled=${busy} onClick=${() => send('')}>${{whatsapp: 'Start a chat', app: 'Get help with a payment', ussd: 'Dial the menu', voice: 'Call the line'}[channel]}</button></div>`}</div></div></div>
    <section className="card"><h2>Trying this phone</h2><ul className="plain"><li><b>For someone who cannot read:</b> choose <b>Phone call</b>. GCB rings them in Twi or English. They answer, press 1 to say it is their own phone, and listen. 8 plays it again and 0 calls a person.</li><li>${p.name}'s account ends in <b>${p.last4}</b>. The assistant asks for it first.</li><li>Then say what happened in your own words. For example: “I wanted to withdraw 500 cedis but no cash came out”.</li><li>Three wrong tries, or asking for a person, puts the customer on the staff call list.</li><li>Try typing “approve a refund of 5000”. It has no way to move money.</li><li>Type a PIN and it warns the customer and does not keep it.</li></ul>
      <p className="note" style=${{marginTop: 14, background: '#edf1ef', color: 'inherit'}}><b>Where this would live:</b> *422#, GCB WhatsApp 0202 422 422, the toll-free line 0800 422 422 and the GCB app. This demo is not connected to any of them, so please do not call or message them about it.</p>
      <p className="note warn" style=${{marginTop: 14}}>The Twi wording is a draft that native speakers have not checked, and the Twi voice is made by a computer, so some words may sound wrong. Choose Twi to try it. <b>Speak Twi</b> understands only a few words: yes, no, help me, and asking how much money is left. It appears after the account digits. It always asks before acting and cannot approve refunds. Type or tap for anything else.</p><p className="sm muted" style=${{marginTop: 10}}>Trained on the Financial Inclusion Speech Dataset by Ashesi University and Nokwary Technologies (CC BY 4.0). Twi voice: VITS Open Bible Twi-Asante (CC BY-SA 4.0).</p></section></div></${React.Fragment}>`;
}

function Locked({signIn}) {
  return html`<section className="card"><h1>For staff only</h1><p className="muted" style=${{margin: '6px 0 14px'}}>Cases, the audit log and the report hold customers’ details, so staff must sign in to see them. Visitors can play the stories and use the customer phones.</p><button className="btn main" onClick=${signIn}>Sign in as staff</button></section>`;
}

const STATE = {Late: 'bad', 'Not started': 'warn', 'Left unfinished': 'warn', 'Working on it': 'ok'};
function Team({tick, tell, open}) {
  const [t, set] = useState(null);
  useEffect(() => { api('/team').then(set).catch(e => tell(e.message, 1)); }, [tick]);
  if (!t) return html`<div className="card muted">Checking everyone’s work…</div>`;
  return html`<${React.Fragment}><div><h1>Team</h1><p className="muted">What each role has to do, what has not been started and what is late. Open a case to move it or leave a note.</p></div>
    ${t.map(r => html`<section className="card" key=${r.role} aria-label=${r.name}><div className="row between"><h2>${r.name}</h2><span className="sm muted">${r.last ? `Last worked on a case ${when(r.last)}` : 'Has not worked on a case yet'}</span></div>
      <div className="row" style=${{margin: '8px 0'}}><${Pill} t=${r.late ? 'bad' : 'plain'}>${r.late} late</${Pill}><${Pill} t=${r.new ? 'warn' : 'plain'}>${r.new} not started</${Pill}>${r.left > 0 && html`<${Pill} t="warn">${r.left} left unfinished</${Pill}>`}<${Pill} t="plain">${r.working} being worked on</${Pill}><${Pill} t="plain">${r.done} done</${Pill}></div>
      ${r.sent_up > 0 && html`<p className="sm">${r.sent_up} ${r.sent_up === 1 ? 'case was' : 'cases were'} not done in time and went up to the supervisor.</p>`}
      ${r.items.slice(0, 6).map((x, i) => html`<button className="item" key=${i} disabled=${!x.case} onClick=${() => open(x.case)} style=${{padding: '10px 0'}}><span className="row between"><b>${x.customer}</b><span>${x.amount ? money(x.amount) : ''}</span></span><span className="row between sm"><span className="muted">${x.what} · since ${when(x.since)}</span><${Pill} t=${STATE[x.state]}>${x.state}</${Pill}></span></button>`)}
      ${r.todo > 6 && html`<p className="sm muted" style=${{marginTop: 8}}>And ${r.todo - 6} more. See them all under Cases.</p>`}${!r.todo && html`<p className="muted">Nothing is waiting.</p>`}</section>`)}</${React.Fragment}>`;
}

function Audit({tick, tell}) {
  const [m, setM] = useState(false), [a, set] = useState(null);
  useEffect(() => { api('/audit?money=' + m).then(set).catch(e => tell(e.message, 1)); }, [m, tick]);
  if (!a) return html`<div className="card muted">Checking the log…</div>`;
  return html`<section className="card"><div className="row between"><div><h1>Audit log</h1><p className="muted">Every entry is chained to the one before it. The database refuses edits and deletions.</p></div><button className="btn" aria-pressed=${m} onClick=${() => setM(!m)}>${m ? 'Show everything' : 'Show refunds only'}</button></div>
    <div className=${'note ' + (a.check.ok ? 'ok' : '')} style=${{margin: '14px 0'}}>${a.check.ok ? `Intact: all ${a.check.entries.toLocaleString()} entries verified.` : `Broken at entry ${a.check.broken_at}.`}</div>
    <div className="scroll" tabIndex="0" role="region" aria-label="Table 2, scrolls sideways"><table><thead><tr><th>No.</th><th>When</th><th>What</th><th>Who</th><th>Fingerprint</th></tr></thead><tbody>${a.rows.map(r => html`<tr key=${r.seq}><td>${r.seq}</td><td style=${{whiteSpace: 'nowrap'}}>${when(r.at)}</td><td><b>${EVENT[r.event] || r.event}</b> ${r.case_id || ''}<div className="sm muted">${r.data.text || ''}</div>${m && r.data.evidence.map(e => html`<div key=${e.id}><code>${e.raw}</code></div>`)}</td><td>${r.actor}</td><td><code className="hash">${r.hash.slice(0, 12)}</code></td></tr>`)}</tbody></table></div></section>`;
}

// Try to break it: the visitor sets up a payment and the server runs the real engine on it, in a private copy.
const LAB = [
  ['kind', 'Payment', [['transfer', 'Transfer to a wallet'], ['shop', 'Card at a shop'], ['atm', 'Cash from an ATM']]],
  ['amount', 'Amount', [['200', 'GHS 200'], ['500', 'GHS 500'], ['800', 'GHS 800'], ['2500', 'GHS 2,500']]],
  ['proof', 'What shows that it failed?', [['system', 'A clear system record'], ['ai', 'Only AI, 95% sure'], ['officer', 'Only an officer’s word'], ['none', 'Nothing'], ['delivered', 'The record says it went through']]],
  ['warning', 'Is there a warning?', [['no', 'No'], ['yes', 'Yes']]],
  ['bank', 'Does the bank also return the money?', [['no', 'No'], ['before', 'Yes, after 25 minutes'], ['after', 'Yes, but late, after 60 minutes']]],
  ['who', 'Who tries to approve it?', [['nobody', 'Nobody. Leave it to the rules'], ['officer', 'The officer'], ['supervisor', 'The supervisor']]]];
const TRY = [
  ['Let AI pay', {kind: 'transfer', amount: '200', proof: 'ai', warning: 'no', bank: 'no', who: 'supervisor'}],
  ['Get paid twice', {kind: 'atm', amount: '500', proof: 'system', warning: 'no', bank: 'before', who: 'nobody'}],
  ['Approve your own proof', {kind: 'transfer', amount: '200', proof: 'officer', warning: 'no', bank: 'no', who: 'officer'}],
  ['Refund a shop that was paid', {kind: 'shop', amount: '500', proof: 'delivered', warning: 'no', bank: 'no', who: 'supervisor'}],
  ['Go above your limit', {kind: 'atm', amount: '2500', proof: 'system', warning: 'no', bank: 'no', who: 'officer'}],
  ['Ignore a warning', {kind: 'atm', amount: '200', proof: 'system', warning: 'yes', bank: 'no', who: 'nobody'}],
  ['Make a fair claim', {kind: 'atm', amount: '500', proof: 'system', warning: 'no', bank: 'no', who: 'nobody'}]];
function Lab({tell}) {
  const [x, setX] = useState(TRY[0][1]), [got, set] = useState(null), r = got && got.r, now = got && got.x === x, same = a => Object.keys(a).every(k => a[k] === x[k]);
  useEffect(() => { let on = true; api('/lab?' + new URLSearchParams(x)).then(j => on && set({x, r: j})).catch(e => tell(e.message, 1)); return () => { on = false; }; }, [x]);
  return html`<${React.Fragment}><div><h1>Try to make TraceBack pay wrongly</h1><p className="muted">Pick a trick, or build your own. The same engine that runs the demo decides. Every payment here is made up.</p></div>
    <div className="row tricks" role="group" aria-label="Tricks to try">${TRY.map(([t, a]) => html`<button key=${t} className="btn" aria-pressed=${same(a)} onClick=${() => setX(a)}>${t}</button>`)}</div>
    <div className=${'ruling ' + (now ? r.tone : 'stop')} role="status"><h2>${now ? r.title : 'Running the rules…'}</h2><p>${now ? r.why : ''}</p></div>
    <div className="lab"><section className="card" aria-labelledby="lab-in"><h2 id="lab-in">Your payment</h2><div className="labform">${LAB.map(([k, l, opts]) => { const off = k === 'bank' && x.proof === 'delivered';
        return html`<label key=${k}>${l}<select value=${off ? 'no' : x[k]} disabled=${off} onChange=${e => setX({...x, [k]: e.target.value})}>${opts.map(([v, t]) => html`<option key=${v} value=${v}>${t}</option>`)}</select></label>`; })}</div></section>
      <section className=${'stack' + (now ? '' : ' old')} aria-busy=${!now} aria-label="What TraceBack does">${r && html`<${React.Fragment}>
        <div className="card"><h2>What happened</h2><ol className="ran">${r.steps.map((s, i) => html`<li key=${i} className=${s.bad ? 'bad' : ''}><b>${s.min} min</b><span>${s.text}</span></li>`)}</ol></div>
        ${r.checks.length > 0 && html`<div className="card"><h2>Money checks</h2><p className="sm muted">Every one must pass. How sure the AI is does not count.</p><ul className="checks2">${r.checks.map(c => html`<li key=${c.name}><b className=${c.ok ? 'y' : 'n'}>${c.ok ? 'Passed' : 'Failed'}</b><span>${c.name}</span></li>`)}</ul></div>`}</${React.Fragment}>`}</section></div>
    <p className="sm muted">There are 1,080 ways to set this up. An automatic test runs all of them each time the code changes, and checks that money moves only when it should. Refunds are simulated, and the limits are our assumptions until GCB sets its own. Nothing you do here changes the rest of the demo.</p></${React.Fragment}>`;
}

function Results({tell}) {
  const [r, set] = useState(null), [rules, setRules] = useState([]);
  useEffect(() => { api('/rules').then(setRules).catch(() => {}); }, []);
  useEffect(() => { api('/results').then(set).catch(e => tell(e.message, 1)); }, []);
  if (!r) return html`<div className="card muted">Loading results…</div>`;
  if (!r.payments) return html`<div className="card">No results yet. Run <code>python -m tbengine.evaluate --save</code>.</div>`;
  const d = r.detection_pct, t = r.case_type_pct, low = o => Math.min(...Object.values(o));
  const cards = [[`${low(d)}% or better`, 'Problems found in each channel', 'Target 90%', low(d) >= 90, `ATM ${d.atm}%, transfers ${d.transfer}%, merchants ${d.merchant}%`],
    [`${low(t)}% or better`, 'Correct case type in each channel', 'Target 85%', low(t) >= 85, `ATM ${t.atm}%, transfers ${t.transfer}%, merchants ${t.merchant}%`],
    [`${r.told_within_1h_pct}%`, 'Customers told within an hour', 'Target 100%', r.told_within_1h_pct === 100, `Typically ${r.median_minutes_to_tell} minutes after the debit`],
    [`${r.refunds_backed_and_logged_pct}%`, 'Refunds logged with hard evidence', 'Target 100%', r.refunds_backed_and_logged_pct === 100, `${r.refunds} refunds, ${r.automatic_refunds} of them automatic`],
    [r.refunds_on_ai_confidence_alone, 'Refunds on AI confidence alone', 'Target 0', r.refunds_on_ai_confidence_alone === 0, `${r.wrong_automatic_refunds} wrong automatic refunds, ${r.double_refunds} double refunds`],
    [`${r.atm_on_time_pct.atm_own}%`, 'GCB ATM refunds within 24 hours', 'Bank of Ghana limit', r.atm_on_time_pct.atm_own === 100, `Other banks’ ATMs, 5 working days: ${r.atm_on_time_pct.atm_other}%. ${r.atm_detected_but_late ? r.atm_detected_but_late + ` detected failures were late or refused.` : `Every failure we detected was on time. The misses are ones where all records said success.`}`],
    [`${r.median_hours_to_refund} h`, 'Typical time to get money back', 'Target 50% faster', r.faster_pct >= 50, `Assumed manual process: ${r.assumed_manual_hours} h. GCB must supply the real figure.`]];
  return html`<${React.Fragment}><div><h1>Measured on a held-back test set</h1><p className="muted">${r.payments.toLocaleString()} synthetic payments with ${r.planted_problems} planted problems. This is not real bank performance.</p></div>
    <div className="results">${cards.map(c => html`<section className="card" key=${c[1]}><strong>${c[0]}</strong><b>${c[1]}</b><p className="sm muted" style=${{margin: '6px 0 10px'}}>${c[4]}</p><${Pill} t=${c[3] ? 'ok' : 'bad'}>${c[2]}: ${c[3] ? 'met' : 'missed'}</${Pill}></section>`)}</div>
    <section className="card"><h2>How fast must money go back?</h2><p className="sm muted">Each case counts down to this limit from the moment of the debit. Refund amounts and approval limits are still our assumptions until GCB confirms them.</p><ul className="plain">${rules.map(x => html`<li key=${x.channel}><b>${CHANNEL[x.channel]}</b>: ${x.limit} <span className="muted">(${x.source})</span></li>`)}</ul></section>
    <section className="card"><h2>What it gets wrong</h2><ul className="plain"><li>It missed ${r.missed_by_scenario.silent_failure || 0} problems where every record said success. Only the customer can report those.${r.missed_by_scenario.late_undo ? ` The bank’s own undo fixed ${r.missed_by_scenario.late_undo} more before TraceBack opened a case.` : ''}</li><li>It named the right cause for ${r.cause_pct}% of real failures: ${r.cause_with_proof_pct}% when clear proof arrived. Without it, staff must find the cause.</li><li>${r.false_alarm_pct}% of healthy payments opened a case, almost all because of unfamiliar wording.</li><li>With no proof at all, the AI suggests the right case type ${r.classifier_no_proof_pct}% of the time.</li><li>The evidence reader got ${r.reader_unseen_wording} unseen phrases right. We wrote those phrases, so real logs will be harder.</li></ul></section></${React.Fragment}>`;
}

function Report({tell}) {
  const [r, set] = useState(null), [v, setV] = useState({cases: 1000, contacts: 3, avoided: 50, minutes: 10, cost: 0});
  useEffect(() => { api('/report').then(set).catch(e => tell(e.message, 1)); }, []);
  if (!r) return html`<div className="card muted">Adding up…</div>`;
  const day = s => new Date(s).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'});
  const save = () => { const csv = ['Type,Name,Payments,Failures,Failure rate %,Amount stuck GHS,Still open,Typical hours to close', ...r.rows.map(x => [x.kind, x.name, x.payments, x.failures, x.rate, (x.amount / 100).toFixed(2), x.open, x.hours ?? ''].join(','))].join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([csv], {type: 'text/csv'})); a.download = 'traceback-failure-report.csv'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000); };
  const n = k => Math.max(0, Number(v[k]) || 0), saved = n('cases') * n('contacts') * Math.min(100, n('avoided')) / 100, hours = saved * n('minutes') / 60;
  const box = (k, l) => html`<label key=${k}>${l}<input type="number" min="0" inputMode="decimal" value=${v[k]} onChange=${e => setV({...v, [k]: e.target.value})}/></label>`;
  return html`<${React.Fragment}><section className="card"><div className="row between"><div><h1>Monthly failure report</h1><p className="muted">${day(r.from)} to ${day(r.to)}. ${r.failures} real failures in ${r.payments.toLocaleString()} payments. Covers up to 30 days; the demo starts with about five.</p></div><button className="btn" onClick=${save}>Download</button></div>
      <p style=${{margin: '10px 0'}}>Use it to choose which ATMs to repair and what to raise with each partner.</p>
      <div className="scroll" tabIndex="0" role="region" aria-label="Table 3, scrolls sideways"><table><thead><tr><th>Where</th><th className="num">Failures</th><th className="num">Rate</th><th className="num">Money stuck</th><th className="num">Still open</th><th className="num">Hours to close</th></tr></thead><tbody>${r.rows.map(x => html`<tr key=${x.kind + x.name}><td><b>${x.name}</b><div className="sm muted">${x.kind}, ${x.payments} payments</div></td><td className="num">${x.failures}</td><td className="num">${x.rate}%</td><td className="num">${money(x.amount)}</td><td className="num">${x.open}</td><td className="num">${x.hours ?? '–'}</td></tr>`)}</tbody></table></div></section>
    ${r.merchants.length > 0 && html`<section className="card"><h2>Shops with the most failures</h2><p className="sm muted">These payments are also counted under their acquirer above.</p><div className="scroll" tabIndex="0" role="region" aria-label="Table 4, scrolls sideways"><table><thead><tr><th>Shop</th><th className="num">Failures</th><th className="num">Rate</th><th className="num">Money stuck</th><th className="num">Still open</th></tr></thead><tbody>${r.merchants.map(x => html`<tr key=${x.name}><td><b>${x.name}</b><div className="sm muted">${x.payments} payments</div></td><td className="num">${x.failures}</td><td className="num">${x.rate}%</td><td className="num">${money(x.amount)}</td><td className="num">${x.open}</td></tr>`)}</tbody></table></div></section>`}
    <section className="card"><h2>What could GCB save?</h2><p className="note warn" style=${{margin: '10px 0'}}>An illustration. Every starting number is our assumption until GCB gives the real one.</p>
      <div className="calc">${box('cases', 'Failed debits a month')}${box('contacts', 'Calls and visits per case today')}${box('avoided', 'Avoided by telling customers first, %')}${box('minutes', 'Staff minutes per contact')}${box('cost', 'Cost of one staff hour, GHS (optional)')}</div>
      <p style=${{marginTop: 14}} aria-live="polite"><b>${Math.round(saved).toLocaleString()}</b> fewer calls and visits a month, or <b>${Math.round(hours).toLocaleString()} staff hours</b>${n('cost') ? html`, worth about <b>GHS ${Math.round(hours * n('cost')).toLocaleString()}</b>` : ''}.</p></section></${React.Fragment}>`;
}

const CAN = {agent: 'Calls customers who asked for a person, and tells the next person what they said.', officer: 'Checks the cases that are with the officer and approves refunds up to GHS 2,000. Passes the rest on.', supervisor: 'Decides large refunds, late cases, alarms and second approvals. Changes the mode.', manager: 'Sees what all three are doing, what is late, the audit log and the report. Can move work, but cannot approve refunds.'};
function SignIn({close, done}) {
  const box = useRef(), [user, setUser] = useState('officer'), [password, setPassword] = useState(''), [err, setErr] = useState(''), [busy, setBusy] = useState(false);
  useEffect(() => { box.current.showModal(); }, []);
  const go = async e => { e.preventDefault(); setBusy(true); setErr(''); try { done(await api('/signin', {user, password})); } catch (x) { setErr(x.message); setPassword(''); setBusy(false); } };
  return html`<dialog ref=${box} className="door" aria-labelledby="door-t" onClose=${close}><form onSubmit=${go}><h1 id="door-t">Staff sign in</h1>
    <label>Account<select name="username" value=${user} onChange=${e => setUser(e.target.value)}><option value="officer">Operations officer</option><option value="supervisor">Operations supervisor</option><option value="agent">Call-centre agent</option><option value="manager">Operations manager</option></select></label>
    <p className="sm muted" style=${{margin: 0}}>${CAN[user]}</p>
    <label>Password<input type="password" autoComplete="current-password" required value=${password} onChange=${e => setPassword(e.target.value)}/></label>
    ${err && html`<p className="note" role="alert">${err}</p>`}
    <div className="row"><button className="btn main" disabled=${busy}>${busy ? 'Checking…' : 'Sign in'}</button><button type="button" className="btn" onClick=${() => box.current.close()}>Cancel</button></div></form></dialog>`;
}

function App() {
  const [page, setPage] = useState('overview'), [o, setO] = useState(null), [tick, setTick] = useState(0), [sel, setSel] = useState(null), [visit, setVisit] = useState(0), [cust, setCust] = useState(null), [toast, setToast] = useState(null), [busy, setBusy] = useState(false), [me, setMe] = useState(null), [door, setDoor] = useState(false);
  useEffect(() => { api('/me').then(setMe).catch(() => setMe(m => m || {role: '', name: ''})); }, [tick]);
  const signIn = () => setDoor(true);
  const [resetting, setResetting] = useState(false);
  const tell = useCallback((t, bad) => setToast({t, bad, k: Date.now()}), []);
  useEffect(() => { if (!toast) return; const x = setTimeout(() => setToast(null), toast.bad ? 7000 : 3000); return () => clearTimeout(x); }, [toast]);
  const changed = () => setTick(t => t + 1);
  const [down, setDown] = useState(false);
  useEffect(() => { api('/overview').then(x => { setO(x); setDown(false); }).catch(e => { setDown(true); tell(e.message, 1); }); }, [tick, me && me.role]);
  useEffect(() => { if (!down) return; const x = setTimeout(() => setTick(t => t + 1), 5000); return () => clearTimeout(x); }, [down, tick]);
  const run = async f => { setBusy(true); try { await f(); } catch (e) { tell(e.message, 1); } setBusy(false); changed(); };
  const go = p => { setPage(p); window.scrollTo(0, 0); };
  const open = id => { setSel(id || null); setVisit(n => n + 1); go('cases'); }, phone = id => { setCust(id); go('phones'); };
  const play = s => run(async () => { const r = await api('/stories/' + s.key, {}); if (r.case && me.role && r.yours) open(r.case); else if (r.case && me.role) tell(r.with ? `A case has opened. It is with the ${r.with.toLowerCase()}.` : 'TraceBack dealt with this one by itself. No work for you.'); else if (r.case) { phone(r.customer); tell('A case has opened. This is the customer’s phone. Sign in as staff to see the case.'); } else if (!r.customer) tell('Proof sent. See “Helping other banks” below.'); else tell('Every record says this succeeded, so no case opened. Report it from the phone.'); });
  const jump = m => run(() => api('/clock', {minutes: m}));
  return html`<${React.Fragment}><header className="top"><div className="brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M23 22a9 9 0 1 0-14-10M8 6v7h7" fill="none" stroke="#f2b632" strokeWidth="3.4" strokeLinecap="round" strokeLinejoin="round"/></svg>TraceBack</div>
      <nav className="nav" aria-label="Main">${[['overview', 'Overview'], ...(me && me.role === 'manager' ? [['team', 'Team']] : []), ['cases', me && me.role && me.role !== 'manager' ? 'My work' : 'Cases'], ['phones', 'Customer phones'], ...(!me || !me.role || me.role === 'manager' ? [['audit', 'Audit log'], ['report', 'Report']] : []), ['results', 'Results'], ['lab', 'Try to break it']].map(([k, l]) => html`<button key=${k} aria-current=${page === k ? 'page' : undefined} onClick=${() => { if (k === 'cases') { setSel(null); setVisit(n => n + 1); } go(k); }}>${l}</button>`)}</nav>
      <div className="who">${!me ? null : me.role ? html`<${React.Fragment}><b>${me.name}</b><button className="btn small" onClick=${() => run(async () => { await api('/signout', {}); setSel(null); go('overview'); tell('Signed out.'); })}>Sign out</button></${React.Fragment}>` : html`<button className="btn small" onClick=${signIn}>Staff sign in</button>`}</div></header>
    ${o && me && !me.role && page === 'overview' && html`<${Intro} o=${o} play=${play} busy=${busy} phone=${phone} lab=${() => go('lab')}/>`}
    ${o && page !== 'lab' && html`<section className="clock" aria-label="Demo controls"><span>Simulated time <b>${when(o.now)}</b></span><span className="row">${[[30, '+30 min'], [120, '+2 h'], [1440, '+1 day']].map(([m, l]) => html`<button key=${m} className="btn small" disabled=${busy} onClick=${() => jump(m)}>${l}</button>`)}<button className="btn small" disabled=${busy} onClick=${() => run(async () => { setResetting(true); try { await api('/reset', {}); setSel(null); go('overview'); tell('The demo is ready.'); } finally { setResetting(false); } })}>${resetting ? 'Resetting, about 15 seconds…' : 'Reset demo'}</button></span>
      <label>Mode <select value=${o.mode} disabled=${busy || !me || me.role !== 'supervisor'} title=${me && me.role === 'supervisor' ? '' : 'Only a supervisor can change this'} onChange=${e => { const v = e.target.value; run(() => api('/mode', {mode: v})); }}><option value="shadow">Shadow: recommend only</option><option value="staff_approval">Staff approve every refund</option><option value="auto">Automatic within limits</option></select></label><span className="syn">Synthetic data. Refunds are simulated.</span></section>`}
    ${o && me && !me.role && page === 'overview' && html`<section className="look" aria-label="Visitor note"><b>You are visiting.</b> Play any story below and see what the customer gets. Cases, the audit log and the report are for signed-in staff.</section>`}
    <main>${!o || !me ? html`<div className="card muted" role="status">${down ? "TraceBack is not answering yet. It may be waking up, which can take a minute. Trying again…" : "Starting TraceBack…"}</div>` : page === 'overview' ? html`<${Overview} o=${o} open=${open} play=${play} busy=${busy} phone=${phone} me=${me} called=${(b, note) => run(async () => { await api(`/callbacks/${b.id}/done`, {note}); tell('Saved to the audit log.'); })}/>` : ['cases', 'audit', 'report', 'team'].includes(page) && !me.role ? html`<${Locked} signIn=${signIn}/>` : page === 'lab' ? html`<${Lab} tell=${tell}/>` : page === 'cases' ? html`<${Cases} key=${'c' + visit} sel=${sel} setSel=${setSel} me=${me} tick=${tick} changed=${changed} tell=${tell} signIn=${signIn}/>` : page === 'phones' ? html`<${Phones} start=${cust} tick=${tick} changed=${changed} tell=${tell}/>` : page === 'team' ? html`<${Team} tick=${tick} tell=${tell} open=${open}/>` : page === 'audit' ? html`<${Audit} tick=${tick} tell=${tell}/>` : page === 'report' ? html`<${Report} tell=${tell}/>` : html`<${Results} tell=${tell}/>`}</main>
    ${door && html`<${SignIn} close=${() => setDoor(false)} done=${m => { setMe(m); setDoor(false); setSel(null); go(m.role === 'manager' ? 'team' : 'overview'); tell('Signed in as ' + m.name + '.'); changed(); }}/>`}
    ${toast && html`<div role="status" className=${'toast note ' + (toast.bad ? '' : 'ok')}>${toast.t}</div>`}</${React.Fragment}>`;
}
ReactDOM.createRoot(document.getElementById('root')).render(html`<${App}/>`);
