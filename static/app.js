const $ = (id) => document.getElementById(id);
const money = (cents) => new Intl.NumberFormat('en-US', {style:'currency', currency:'USD'}).format(cents / 100);
const icons = {room:'🛏', playroom:'🧸', dishwasher:'🍽', clothes:'👕', dog:'🐾'};
let busy = false;
let ready = false;
let pending = null;
function status(message, error = false) { $('status').textContent = message; $('status').classList.toggle('error', error); }
function lock(value) { busy = value; document.querySelectorAll('button').forEach(b => b.disabled = value || !ready); }
function render(state) {
  $('balance').textContent = money(state.balance);
  $('chores').replaceChildren();
  for (const chore of state.chores) {
    const card = document.createElement('div'); card.className = 'chore';
    const icon = document.createElement('span'); icon.className = 'chore-icon'; icon.textContent = icons[chore.id]; icon.setAttribute('aria-hidden','true');
    const name = document.createElement('span'); name.className = 'chore-name'; name.textContent = chore.name;
    const button = document.createElement('button'); button.textContent = `+ ${money(chore.amount)}`;
    button.setAttribute('aria-label', `Complete ${chore.name}, earn ${money(chore.amount)}`);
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
    $('transaction-rows').append(row);
  }
}
async function save(payload, message) {
  if (busy) return;
  const signature = JSON.stringify(payload);
  // Reuse the key after an uncertain network failure so retrying cannot double-charge.
  if (!pending || pending.signature !== signature) pending = {signature, id:crypto.randomUUID()};
  lock(true); status('Saving…');
  try {
    const response = await fetch('/api/transactions', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({...payload, request_id:pending.id})});
    const data = await response.json();
    if (!response.ok) { pending = null; throw new Error(data.error || 'Could not save.'); }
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
