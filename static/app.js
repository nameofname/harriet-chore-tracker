const $ = (id) => document.getElementById(id);
const money = (cents) => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(cents / 100);
const icons = {room:'🛏', playroom:'🧸', dishwasher:'🍽', clothes:'👕', dog:'🐾'};
let busy = false;
let ready = false;
let pending = null;
let cooldowns = {};
try { cooldowns = JSON.parse(sessionStorage.getItem('choreCooldowns') || '{}') || {}; } catch {}
function updateButtons() {
  document.querySelectorAll('button').forEach(button => {
    const seconds = Math.max(0, Math.ceil(((cooldowns[button.dataset.choreId] || 0) - Date.now()) / 1000));
    button.disabled = busy || !ready || seconds > 0;
    if (button.dataset.choreId) {
      button.textContent = seconds ? `Wait ${seconds}s` : button.dataset.label;
      button.setAttribute('aria-label', seconds ? `${button.dataset.accessibleLabel}. Available in ${seconds} seconds` : button.dataset.accessibleLabel);
    }
  });
}
setInterval(updateButtons, 250);
function status(message, error = false) { $('status').textContent = message; $('status').classList.toggle('error', error); }
function lock(value) { busy = value; updateButtons(); }
function render(state) {
  $('dev-banner').hidden = !state.dev;
  document.title = state.dev ? 'TEST — Harriet’s Chore Tracker' : 'Harriet’s Chore Tracker';
  $('balance').textContent = money(state.balance);
  $('chores').replaceChildren();
  for (const chore of state.chores) {
    const card = document.createElement('div'); card.className = 'chore';
    const icon = document.createElement('span'); icon.className = 'chore-icon'; icon.textContent = icons[chore.id]; icon.setAttribute('aria-hidden','true');
    const name = document.createElement('span'); name.className = 'chore-name'; name.textContent = chore.name;
    const button = document.createElement('button'); button.textContent = `+ ${money(chore.amount)}`;
    button.dataset.choreId = chore.id; button.dataset.label = button.textContent;
    button.dataset.accessibleLabel = `Complete ${chore.name}, earn ${money(chore.amount)}`;
    button.onclick = () => save({type:'chore', chore_id:chore.id}, `${chore.name} complete! ${money(chore.amount)} added.`);
    card.append(icon, name, button); $('chores').append(card);
  }
  $('count').textContent = `${state.transactions.length} transaction${state.transactions.length === 1 ? '' : 's'}`;
  $('empty').hidden = state.transactions.length > 0;
  $('transactions').hidden = state.transactions.length === 0;
  $('transaction-rows').replaceChildren();
  for (const transaction of state.transactions) {
    const row = document.createElement('tr');
    const values = [transaction.description, new Date(transaction.created_at).toLocaleString([], {month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit'}), `${transaction.amount > 0 ? '+' : '−'}${money(Math.abs(transaction.amount))}`, money(transaction.balance)];
    values.forEach((value, index) => { const cell = document.createElement('td'); cell.textContent = value; if(index === 2) cell.className = transaction.amount > 0 ? 'positive' : 'negative'; row.append(cell); });
    const action = document.createElement('td');
    const remove = document.createElement('button'); remove.className = 'delete-transaction'; remove.textContent = 'Delete';
    remove.setAttribute('aria-label', `Delete ${transaction.description}, ${money(Math.abs(transaction.amount))}`);
    remove.onclick = () => {
      if (busy) return;
      const effect = transaction.amount > 0 ? 'decrease' : 'increase';
      if (confirm(`Delete “${transaction.description}”? This will ${effect} the balance by ${money(Math.abs(transaction.amount))}. This cannot be undone.`)) {
        save({type:'delete', transaction_id:transaction.id, transaction_key:transaction.request_id}, 'Transaction deleted. Balance updated.');
      }
    };
    action.append(remove); row.append(action);
    $('transaction-rows').append(row);
  }
}
async function save(payload, message) {
  if (busy || (payload.type === 'chore' && (cooldowns[payload.chore_id] || 0) > Date.now())) return;
  const signature = JSON.stringify(payload);
  // Reuse the key after an uncertain network failure so retrying cannot double-charge.
  if (!pending || pending.signature !== signature) pending = {signature, id:crypto.randomUUID()};
  lock(true); status('Saving…');
  try {
    const response = await fetch('/api/transactions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({...payload, request_id:pending.id})});
    const data = await response.json();
    if (!response.ok) { pending = null; throw new Error(data.error || 'Could not save.'); }
    if (payload.type === 'chore') {
      cooldowns[payload.chore_id] = Date.now() + 10000;
      try { sessionStorage.setItem('choreCooldowns', JSON.stringify(cooldowns)); } catch {}
    }
    pending = null; render(data); status(message);
    if (payload.type === 'deduction') $('deduction').reset();
  } catch (error) { status(`${error.message} Please check and try again.`, true); }
  finally { lock(false); }
}
$('deduction').addEventListener('submit', event => {
  event.preventDefault();
  const raw = $('amount').value;
  if (!/^\d+(\.\d{1,2})?$/.test(raw)) { status('Enter a positive amount with at most two decimal places.', true); return; }
  const [dollars, cents = ''] = raw.split('.');
  const amount = Number(dollars) * 100 + Number(cents.padEnd(2, '0'));
  const description = $('description').value.trim();
  if (!description || amount <= 0) { status('Enter an amount and a description.', true); return; }
  save({type:'deduction', amount, description}, `${money(amount)} deducted for ${description}.`);
});
async function load() {
  try {
    const response = await fetch('/api/state');
    if (!response.ok) throw new Error('Could not load your tracker.');
    render(await response.json()); ready = true; lock(false); status('Ready for a little progress?');
  } catch { status('Could not connect. Make sure the local server is running, then refresh.', true); }
}
load();
