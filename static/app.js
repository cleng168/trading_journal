const tg = window.Telegram?.WebApp;
if (tg) { tg.ready(); tg.expand(); }
const $ = id => document.getElementById(id);
const todayISO = () => new Date().toLocaleDateString('en-CA');
let shownMonth = new Date(); shownMonth.setDate(1);
let trades = [], calendar = {}, editingId = null;
const money = n => (Number(n) < 0 ? '-$' : '$') + Math.abs(Number(n || 0)).toLocaleString(undefined,{minimumFractionDigits:2,maximumFractionDigits:2});
const monthKey = d => `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}`;
const authHeaders = {'Content-Type':'application/json', ...(tg?.initData ? {'X-Telegram-Init-Data':tg.initData} : {})};
async function api(url, options={}) {
  const res = await fetch(url,{...options,headers:{...authHeaders,...options.headers}});
  const data = await res.json();
  if(!res.ok) throw new Error(data.error || 'Request failed');
  return data;
}
function toast(msg){$('toast').textContent=msg;$('toast').classList.add('show');setTimeout(()=>$('toast').classList.remove('show'),2200)}
function setPage(page){
  document.querySelectorAll('.tab').forEach(b=>b.classList.toggle('active',b.dataset.page===page));
  document.querySelectorAll('.page').forEach(p=>p.classList.toggle('active',p.id===`page-${page}`));
  if(page==='statistics') loadStats($('stats-month-filter').value);
  if(page==='trades') loadTrades();
}
document.querySelectorAll('.tab').forEach(b=>b.addEventListener('click',()=>setPage(b.dataset.page)));
function monthLabel(d){return d.toLocaleDateString(undefined,{month:'long',year:'numeric'})}
async function loadCalendar(){
  const key=monthKey(shownMonth); $('month-title').textContent=monthLabel(shownMonth);
  try{
    [calendar,trades]=await Promise.all([api(`/api/calendar?month=${key}`),api(`/api/trades?month=${key}`)]);
    renderCalendar(); $('trade-count-badge').textContent=trades.length;
    const vals=Object.values(calendar), pnl=vals.reduce((s,x)=>s+x.pnl,0);
    $('calendar-days').textContent=vals.length;
    $('calendar-pnl').textContent=money(pnl); $('calendar-pnl').className=pnl>=0?'positive':'negative';
  }catch(e){toast(e.message)}
}
function renderCalendar(){
  const grid=$('calendar-grid');grid.innerHTML='';
  ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].forEach(w=>{const el=document.createElement('div');el.className='weekday';el.textContent=w;grid.append(el)});
  const first=new Date(shownMonth.getFullYear(),shownMonth.getMonth(),1);
  const start=new Date(first);start.setDate(1-first.getDay());
  for(let i=0;i<42;i++){
    const d=new Date(start);d.setDate(start.getDate()+i);
    const key=d.toLocaleDateString('en-CA'), info=calendar[key];
    const el=document.createElement('div');el.className='day';
    if(d.getMonth()!==shownMonth.getMonth())el.classList.add('muted');
    if(key===todayISO())el.classList.add('today');
    if(info)el.classList.add(info.pnl>=0?'profit':'loss');
    const num=document.createElement('div');num.className='day-num';num.textContent=d.getDate();el.append(num);
    if(info){const p=document.createElement('div');p.className='day-pnl '+(info.pnl>=0?'positive':'negative');p.textContent=(info.pnl>=0?'+':'')+money(info.pnl);el.append(p);
      const c=document.createElement('div');c.className='day-count';c.textContent=`${info.trades} trade${info.trades===1?'':'s'}`;el.append(c)}
    el.addEventListener('click',()=>{if(info){$('trade-month-filter').value=key.slice(0,7);setPage('trades');}});
    grid.append(el);
  }
}
$('prev-month').onclick=()=>{shownMonth.setMonth(shownMonth.getMonth()-1);loadCalendar()};
$('next-month').onclick=()=>{shownMonth.setMonth(shownMonth.getMonth()+1);loadCalendar()};
function openModal(trade=null){
  editingId=trade?.id??null;$('trade-form').reset();$('trade-id').value=trade?.id??'';
  $('modal-title').textContent=trade?'Edit trade':'Add trade';$('trade-date').value=trade?.trade_date||todayISO();
  $('symbol').value=trade?.symbol||'XAUUSD';$('direction').value=trade?.direction||'Buy';
  $('entry').value=trade?.entry_price??'';$('exit').value=trade?.exit_price??'';$('lot').value=trade?.lot_size??'';
  $('sl').value=trade?.stop_loss??'';$('tp').value=trade?.take_profit??'';$('pnl').value=trade?.pnl??'';
  $('status').value=trade?.status||'Closed';$('notes').value=trade?.notes||'';
  $('form-error').textContent='';$('trade-modal').hidden=false;
}
function closeModal(){$('trade-modal').hidden=true}
$('add-trade-calendar').onclick=()=>openModal();$('add-trade-list').onclick=()=>openModal();
$('close-modal').onclick=closeModal;$('cancel-modal').onclick=closeModal;
$('trade-modal').addEventListener('click',e=>{if(e.target===$('trade-modal'))closeModal()});
$('trade-form').addEventListener('submit',async e=>{
  e.preventDefault();
  const payload={trade_date:$('trade-date').value,symbol:$('symbol').value,direction:$('direction').value,
    entry_price:$('entry').value,exit_price:$('exit').value,lot_size:$('lot').value,
    stop_loss:$('sl').value,take_profit:$('tp').value,pnl:$('pnl').value,
    status:$('status').value,notes:$('notes').value};
  try{
    await api(editingId?`/api/trades/${editingId}`:'/api/trades',{method:editingId?'PUT':'POST',body:JSON.stringify(payload)});
    closeModal();toast(editingId?'Trade updated':'Trade saved');shownMonth=new Date(payload.trade_date+'T00:00:00');shownMonth.setDate(1);
    await loadCalendar();if($('page-trades').classList.contains('active'))loadTrades();
    if($('page-statistics').classList.contains('active'))loadStats($('stats-month-filter').value);
  }catch(err){$('form-error').textContent=err.message}
});
async function loadTrades(){
  const month=$('trade-month-filter').value;
  try{trades=await api('/api/trades'+(month?`?month=${month}`:''));renderTrades()}catch(e){toast(e.message)}
}
function renderTrades(){
  const list=$('trade-list');list.innerHTML='';
  if(!trades.length){list.innerHTML='<div class="empty">No trades recorded yet.<br>Tap “Add” to create your first record.</div>';return}
  trades.forEach(t=>{
    const el=document.createElement('div');el.className='trade-item';
    const main=document.createElement('div');main.className='trade-main';
    const sym=document.createElement('div');sym.className='trade-symbol';sym.textContent=`${t.symbol} · ${t.direction}`;
    const meta=document.createElement('div');meta.className='trade-meta';meta.textContent=`${t.trade_date}  •  ${t.status}${t.lot_size?`  •  ${t.lot_size} lot`:''}`;
    main.append(sym,meta);
    const actions=document.createElement('div');actions.className='trade-actions';
    const pnl=document.createElement('div');pnl.className='trade-pnl '+(t.pnl>=0?'positive':'negative');pnl.textContent=(t.pnl>=0?'+':'')+money(t.pnl);
    const edit=document.createElement('button');edit.className='mini-btn';edit.textContent='Edit';edit.onclick=()=>openModal(t);
    const del=document.createElement('button');del.className='mini-btn';del.textContent='Delete';del.onclick=async()=>{if(confirm('Delete this trade record?')){try{await api(`/api/trades/${t.id}`,{method:'DELETE'});toast('Trade deleted');await loadTrades();await loadCalendar()}catch(e){toast(e.message)}}};
    actions.append(pnl,edit,del);el.append(main,actions);list.append(el);
  });
}
$('trade-month-filter').onchange=loadTrades;
$('clear-filter').onclick=()=>{$('trade-month-filter').value='';loadTrades()};
async function loadStats(month=''){
  try{
    const s=await api('/api/stats'+(month?`?month=${month}`:''));
    $('stat-pnl').textContent=money(s.total_pnl);$('stat-pnl').className=s.total_pnl>=0?'positive':'negative';
    $('stat-winrate').textContent=s.win_rate+'%';$('stat-trades').textContent=s.trade_count;
    $('stat-days').textContent=s.trading_days;$('stat-gross-profit').textContent=money(s.gross_profit);
    $('stat-gross-loss').textContent=money(s.gross_loss);$('stat-factor').textContent=s.profit_factor??'—';
    $('stat-average').textContent=money(s.average_pnl);
  }catch(e){toast(e.message)}
}
$('stats-month-filter').onchange=()=>loadStats($('stats-month-filter').value);
$('stats-all').onclick=()=>{$('stats-month-filter').value='';loadStats()};
if(tg?.initDataUnsafe?.user?.first_name)$('welcome').textContent=`Welcome, ${tg.initDataUnsafe.user.first_name}`;
loadCalendar();
